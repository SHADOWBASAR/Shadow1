"""Regression tests for scripts/release/gitops_guard.py using isolated Git repos."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "gitops_guard", REPO_ROOT / "scripts" / "release" / "gitops_guard.py"
)
guard = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(guard)


def _sample_cargo_toml(crate_count: int) -> str:
    lines = ['[package]', 'name = "shadow-rust-controller"', 'version = "0.1.0"', '', '[dependencies]']
    for idx in range(crate_count):
        lines.append(f'local_crate_{idx} = {{ path = "../crates/c{idx}" }}')
    return "\n".join(lines) + "\n"


def _sample_lib_rs(crate_count: int, include_monitor: bool = True) -> str:
    monitor_line = "pub mod monitor;\n" if include_monitor else "// removed\n"
    return (
        f"{monitor_line}"
        f"pub fn bound_local_crates_count() -> usize {{\n    {crate_count}\n}}\n"
    )


class GitOpsGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self._git("init", "-q")
        self._git("config", "user.email", "gitops-test@example.invalid")
        self._git("config", "user.name", "GitOps Test")
        self._git("config", "core.autocrlf", "false")

        self._write("rust_controller/Cargo.toml", _sample_cargo_toml(28))
        self._write("rust_controller/src/lib.rs", _sample_lib_rs(28, include_monitor=True))
        self._write("data/memory/cognee_memory.json", '{"ok": true}\n')
        self._write(
            "docs/coordination.json",
            json.dumps(
                {"current_execution": {"owner": "shadow-coordinator", "full_loop_accepted": False}},
                indent=2,
            )
            + "\n",
        )
        self._write("docs/progress.json", '{"status": "ok"}\n')
        self._write("app.py", "def run():\n    return 1\n")
        self._git("add", ".")
        self._git("commit", "-qm", "initial")

    def _git(self, *args: str) -> bytes:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout

    def _write(self, rel: str, text: str) -> None:
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")

    def test_empty_staged_index_fails_closed(self):
        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("empty_staged_index", res["errors"])

    def test_explicit_allowlist_passes_and_blocks_outside_claim(self):
        self._write("app.py", "def run():\n    return 2\n")
        self._git("add", "app.py")

        ok_res = guard.check_staged(self.root, allowed_paths=["app.py"])
        self.assertTrue(ok_res["ok"], ok_res)

        blocked_res = guard.check_staged(self.root, allowed_paths=["other.py"])
        self.assertFalse(blocked_res["ok"])
        self.assertIn("outside_allowed_claim:app.py", blocked_res["errors"])

    def test_forbidden_db_legacy_and_memory_deletion_blocked(self):
        self._write("data/memory/asi_arch_memory.db", "sqlite-bytes")
        self._write("data/memory/sync.jsonl.legacy_quarantine", "legacy")
        self._write("artifacts/ref-run-2026-11-18/extra.json", "{}")
        (self.root / "data/memory/cognee_memory.json").unlink()
        self._git(
            "add",
            "data/memory/asi_arch_memory.db",
            "data/memory/sync.jsonl.legacy_quarantine",
            "artifacts/ref-run-2026-11-18/extra.json",
            "data/memory/cognee_memory.json",
        )
        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        joined = "\n".join(res["errors"])
        self.assertIn("forbidden_suffix:.db:data/memory/asi_arch_memory.db", joined)
        self.assertIn("forbidden_legacy_backup:data/memory/sync.jsonl.legacy_quarantine", joined)
        self.assertIn("forbidden_prefix:artifacts/ref-run-2026-11-18/", joined)
        self.assertIn("forbidden_delete_memory_asset:data/memory/cognee_memory.json", joined)

    def test_f27_f28_blocks_crate_reduction_or_monitor_removal(self):
        self._write("rust_controller/Cargo.toml", _sample_cargo_toml(20))
        self._write("rust_controller/src/lib.rs", _sample_lib_rs(20, include_monitor=False))
        self._git("add", "rust_controller/Cargo.toml", "rust_controller/src/lib.rs")

        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("f27_local_crates_mismatch:expected=28,found=20", res["errors"])
        self.assertIn("f27_missing_pub_mod_monitor", res["errors"])
        self.assertIn("f27_bound_local_crates_count_mismatch:expected=28,found=20", res["errors"])

    def test_invalid_coordination_json_and_secret_leak_blocked(self):
        self._write("docs/coordination.json", '{"current_execution": {"owner": "rogue-agent"}}\n')
        self._write("app.py", 'KEY = "suiprivkey1qpzry9x8gf2tvdw0s3jn54khce6mua7l"\n')
        self._git("add", "docs/coordination.json", "app.py")

        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        self.assertTrue(any(e.startswith("invalid_coordination_owner:") for e in res["errors"]), res["errors"])
        self.assertIn("potential_secret_leak:sui_private_key:app.py", res["errors"])

    def test_sync_manifest_roundtrip_and_tamper_detection(self):
        base = self._git("rev-parse", "HEAD").decode().strip()
        self._write("app.py", "def run():\n    return 42\n")
        self._write("new_mod.py", "VALUE = 7\n")
        self._git("add", "app.py", "new_mod.py")
        self._git("commit", "-qm", "update")
        head = self._git("rev-parse", "HEAD").decode().strip()

        manifest = guard.build_sync_manifest(self.root, f"{base}..{head}")
        self.assertEqual(sorted(manifest["files"].keys()), ["app.py", "new_mod.py"])

        # Mirror synced files into a separate target directory (simulating VM Shadow1)
        with tempfile.TemporaryDirectory() as vm_tmp:
            vm_dir = Path(vm_tmp)
            (vm_dir / "app.py").write_text("def run():\n    return 42\n", encoding="utf-8", newline="\n")
            (vm_dir / "new_mod.py").write_text("VALUE = 7\n", encoding="utf-8", newline="\n")

            ok = guard.verify_sync_manifest(vm_dir, manifest)
            self.assertTrue(ok["ok"], ok)
            self.assertEqual(ok["matched_files"], 2)

            # Mutate one file on target -> fail-closed SHA-256 mismatch
            (vm_dir / "app.py").write_text("def run():\n    return 99\n", encoding="utf-8", newline="\n")
            bad = guard.verify_sync_manifest(vm_dir, manifest)
            self.assertFalse(bad["ok"])
            self.assertTrue(any(e.startswith("sha256_mismatch:app.py:") for e in bad["errors"]))

            # Tamper manifest digest -> fail-closed
            tampered = copy.deepcopy(manifest)
            tampered["manifest_digest"] = "0" * 64
            bad_digest = guard.verify_sync_manifest(vm_dir, tampered)
            self.assertFalse(bad_digest["ok"])
            self.assertIn("manifest_digest_mismatch", bad_digest["errors"])

    def test_live_shadow1_repo_passes_f27_f28_protection_check(self):
        res = guard.check_protection(REPO_ROOT)
        self.assertTrue(res["ok"], res)

    def test_live_shadow1_repo_passes_check_doc_integrity(self):
        res = guard.check_doc_integrity(REPO_ROOT)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["checked_taxonomy"]["classes_count"], 30)
        self.assertEqual(res["checked_taxonomy"]["causal_edges_count"], 6)
        self.assertEqual(res["checked_taxonomy"]["oracle_holes_count"], 7)
        self.assertEqual(res["checked_taxonomy"]["accumulation_metrics_count"], 10)
        self.assertGreaterEqual(res["mermaid_blocks_found"], 4)

        # Baseline bytes check passes when sizes match
        plan_rel = "docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md"
        plan_bytes = res["checked_documents"][plan_rel]
        res_baseline = guard.check_doc_integrity(REPO_ROOT, baseline_bytes={plan_rel: plan_bytes})
        self.assertTrue(res_baseline["ok"], res_baseline)

    def test_check_doc_integrity_fixtures_positive_and_negative(self):
        def _make_valid_taxonomy():
            return {
                "version": "1.0.0",
                "taxonomy_id": "SHADOW_CANONICAL_DEFECT_TAXONOMY_V1",
                "channels": list(guard.EXPECTED_CHANNELS),
                "roles": list(guard.EXPECTED_ROLES),
                "causal_edges": list(guard.EXPECTED_CAUSAL_EDGES),
                "oracle_holes": [
                    {
                        "id": i,
                        "framework": f"framework_{i}",
                        "hole": f"oracle_hole_{i}",
                        "mitigation": f"mitigation_{i}",
                    }
                    for i in range(1, 8)
                ],
                "accumulation_metrics": list(guard.EXPECTED_ACCUMULATION_METRICS),
                "classes": {
                    cid: {
                        "channel": "Betrag",
                        "role": "Produzent",
                        "name": f"Defect {cid}",
                        "description": f"Description for {cid}",
                    }
                    for cid in guard.EXPECTED_DEFECT_CLASSES
                },
            }

        def _make_valid_plan_doc():
            return (
                "# Full Architecture Master Plan\n\n"
                "```mermaid\n"
                "graph TD;\n"
                "    S1 --> S2 --> S3 --> S4;\n"
                "```\n\n"
                "```mermaid\n"
                '    subgraph E13["Ebene 1-3"]\n'
                "        A --> B\n"
                "    end\n"
                '    subgraph E46["Ebene 4-6"]\n'
                "        B --> C\n"
                "    end\n"
                '    subgraph E79["Ebene 7-9"]\n'
                "        C --> D\n"
                "    end\n"
                "```\n\n"
                "```mermaid\n"
                "flowchart LR;\n"
                "    X --> Y;\n"
                "```\n\n"
                "```mermaid\n"
                "flowchart TD;\n"
                "    Z1 --> Z2;\n"
                "```\n"
            )

        tax_rel = guard.CANONICAL_TAXONOMY_PATH
        plan_rel = "docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md"
        master_rel = "docs/00-MASTER-ARCHITECTURE-PLAN.md"
        impl_rel = "implementation_plan.md"

        self._write(master_rel, "# Master Architecture Plan\nContent here.\n")
        self._write(impl_rel, "# Implementation Plan\nRestoration contract.\n")
        self._write(plan_rel, _make_valid_plan_doc())
        self._write(tax_rel, json.dumps(_make_valid_taxonomy(), indent=2))

        # Positive case: all intact
        pos_res = guard.check_doc_integrity(self.root)
        self.assertTrue(pos_res["ok"], pos_res)
        self.assertEqual(pos_res["checked_taxonomy"]["classes_count"], 30)
        self.assertEqual(pos_res["checked_taxonomy"]["causal_edges_count"], 6)
        self.assertEqual(pos_res["checked_taxonomy"]["oracle_holes_count"], 7)
        self.assertEqual(pos_res["checked_taxonomy"]["accumulation_metrics_count"], 10)
        self.assertEqual(pos_res["mermaid_blocks_found"], 4)

        # Negative case: missing class F5
        bad_tax = _make_valid_taxonomy()
        del bad_tax["classes"]["F5"]
        self._write(tax_rel, json.dumps(bad_tax))
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("taxonomy_missing_classes:F5", res["errors"])

        # Negative case: invalid channel and role
        bad_tax = _make_valid_taxonomy()
        bad_tax["classes"]["A1"]["channel"] = "UngueltigerKanal"
        bad_tax["classes"]["A1"]["role"] = "UngueltigeRolle"
        bad_tax["classes"]["A1"]["description"] = "   "
        self._write(tax_rel, json.dumps(bad_tax))
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("taxonomy_class_invalid_channel:A1:UngueltigerKanal", res["errors"])
        self.assertIn("taxonomy_class_invalid_role:A1:UngueltigeRolle", res["errors"])
        self.assertIn("taxonomy_class_missing_description:A1", res["errors"])

        # Negative case: missing causal edge
        bad_tax = _make_valid_taxonomy()
        bad_tax["causal_edges"].remove("MASKS_WITH_DUST")
        self._write(tax_rel, json.dumps(bad_tax))
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("taxonomy_missing_causal_edges:MASKS_WITH_DUST", res["errors"])

        # Negative case: oracle holes count mismatch (6 instead of 7)
        bad_tax = _make_valid_taxonomy()
        bad_tax["oracle_holes"].pop()
        self._write(tax_rel, json.dumps(bad_tax))
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("taxonomy_oracle_holes_count_mismatch:expected=7,found=6", res["errors"])

        # Negative case: missing accumulation metric
        bad_tax = _make_valid_taxonomy()
        bad_tax["accumulation_metrics"].remove("reproducibility_score")
        self._write(tax_rel, json.dumps(bad_tax))
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("taxonomy_missing_accumulation_metrics:reproducibility_score", res["errors"])

        # Restore valid taxonomy
        self._write(tax_rel, json.dumps(_make_valid_taxonomy()))

        # Negative case: missing protected doc
        (self.root / master_rel).unlink()
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn(f"missing_protected_doc:{master_rel}", res["errors"])
        self._write(master_rel, "# Master\n")

        # Negative case: empty protected doc
        self._write(impl_rel, "   \n")
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn(f"empty_protected_doc:{impl_rel}", res["errors"])
        self._write(impl_rel, "# Implementation Plan\n")

        # Negative case: insufficient mermaid blocks (< 4)
        self._write(plan_rel, "# Plan\n```mermaid\ngraph TD; S1 --> S2 --> S3 --> S4; Ebene 1-3; Ebene 4-6; Ebene 7-9;\n```\n")
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertTrue(any("insufficient_mermaid_blocks:" in e for e in res["errors"]), res["errors"])

        # Negative case: missing S4
        bad_plan = _make_valid_plan_doc().replace("S4", "S_X")
        self._write(plan_rel, bad_plan)
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn(f"missing_architecture_section:{plan_rel}:S4", res["errors"])

        # Negative case: missing Ebene 7-9
        bad_plan = _make_valid_plan_doc().replace("Ebene 7-9", "Ebene X")
        self._write(plan_rel, bad_plan)
        res = guard.check_doc_integrity(self.root)
        self.assertFalse(res["ok"])
        self.assertIn(f"missing_architecture_layer:{plan_rel}:Ebene 7-9", res["errors"])

        # Restore valid plan doc
        self._write(plan_rel, _make_valid_plan_doc())

        # Baseline bytes test: shrinking > 5% fails, <= 5% passes
        cur_size = (self.root / plan_rel).stat().st_size
        # Baseline = cur_size / 0.90 -> current is ~90% of baseline (shrunk by 10% > 5%) -> fail
        fail_baseline = {plan_rel: int(cur_size / 0.90)}
        res_fail = guard.check_doc_integrity(self.root, baseline_bytes=fail_baseline)
        self.assertFalse(res_fail["ok"])
        self.assertTrue(any(e.startswith(f"plan_shrunk_beyond_tolerance:{plan_rel}") for e in res_fail["errors"]))

        # Baseline = cur_size / 0.98 -> current is ~98% of baseline (shrunk by 2% <= 5%) -> pass
        pass_baseline = {plan_rel: int(cur_size / 0.98)}
        res_pass = guard.check_doc_integrity(self.root, baseline_bytes=pass_baseline)
        self.assertTrue(res_pass["ok"], res_pass)

    def test_cli_check_doc_integrity_command(self):
        exit_code = guard.main(["check-doc-integrity", "--root", str(REPO_ROOT)])
        self.assertEqual(exit_code, 0)

    def test_bundle_backup_tree_kuzu_and_oversized_blobs_blocked(self):
        self._write("artifacts/release_stage.bundle", "bundle-bytes")
        self._write("backups/jetson_ro_backup/memory/kuzu_db", "kuzu-bytes")
        self._write("big_blob.bin", "X" * 2048)
        self._git(
            "add",
            "artifacts/release_stage.bundle",
            "backups/jetson_ro_backup/memory/kuzu_db",
            "big_blob.bin",
        )
        res = guard.check_staged(self.root, max_blob_bytes=1024)
        self.assertFalse(res["ok"])
        joined = "\n".join(res["errors"])
        self.assertIn("forbidden_suffix:.bundle:artifacts/release_stage.bundle", joined)
        self.assertIn("forbidden_kuzu_db_path:backups/jetson_ro_backup/memory/kuzu_db", joined)
        self.assertIn("staged_blob_too_large:big_blob.bin:bytes=2048,limit=1024", joined)

    def test_check_push_safety_detects_oversized_and_forbidden_commits(self):
        base = self._git("rev-parse", "HEAD").decode().strip()
        self._write("app.py", "def run():\n    return 7\n")
        self._git("add", "app.py")
        self._git("commit", "-qm", "clean-commit")
        clean_head = self._git("rev-parse", "HEAD").decode().strip()

        clean_res = guard.check_push_safety(self.root, f"{base}..{clean_head}", max_blob_bytes=1024)
        self.assertTrue(clean_res["ok"], clean_res)
        self.assertEqual(clean_res["commits_checked"], 1)

        self._write("artifacts/release_bad.bundle", "Y" * 4096)
        self._git("add", "artifacts/release_bad.bundle")
        self._git("commit", "-qm", "bad-bundle-commit")
        bad_head = self._git("rev-parse", "HEAD").decode().strip()

        bad_res = guard.check_push_safety(self.root, f"{base}..{bad_head}", max_blob_bytes=1024)
        self.assertFalse(bad_res["ok"])
        joined = "\n".join(bad_res["errors"])
        self.assertIn("forbidden_suffix:.bundle:artifacts/release_bad.bundle", joined)
        self.assertIn("oversized_blob_gt_limit:", joined)
        self.assertEqual(
            guard.main(
                ["check-push-safety", "--root", str(self.root), "--range", f"{base}..{bad_head}", "--max-blob-bytes", "1024"]
            ),
            1,
        )


if __name__ == "__main__":
    unittest.main()
