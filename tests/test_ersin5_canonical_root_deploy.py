#!/usr/bin/env python3
"""Focused contract test for TASK_ID=ERSIN5-CANONICAL-ROOT-DEPLOY (2026-12-31).

Stdlib-only (unittest) so it runs with a bare python3 on the Ersin5 VMs
(no pytest module required). It verifies the canonical-root unification and
the dual-VM deploy contract WITHOUT performing any deployment:

  1. config/environments.json + config/azure-targets.json carry the ONE
     canonical root (/srv/shadow/prod) incl. venv/runtime/backups and the
     compat-symlink rule for /srv/shadow/venvs/shadow.
  2. Live prod HEAD b872f582a5620f8be69ff5f4985208aa69753c11 and candidate
     2a1440ad90951ddeacb7fcb09662bd0de57cbc98 are recorded as facts, with an
     explicit NOT_DEPLOYED status (no deployment claimed).
  3. scripts/ops/deploy_ersin5_dual_vm.sh implements: dry-run default,
     separated --apply/--start, rollback, 3-remote source selection
     (origin/gitlab/azure), exact-commit enforcement, flock staging gates
     (CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', -j2), hash-locked
     dependencies as supported, role-correct unit installation from the
     role_units SSOT, backups before mutation and reader readbacks (JSON).
  4. setup_ersin5_vm1_movy.sh / setup_ersin5_vm2_frameworks.sh use the
     canonical root/venv and never install into /srv/shadow/venvs/shadow
     (compat symlink only).
  5. scripts/monitoring/systemd/*.service reference only canonical
     /srv/shadow/prod paths and the canonical venv.
  6. docs/reports/2026-12-29-ersin5-deployment-runbook.md documents the
     canonical root, both revisions, the deploy script and the honesty
     boundary (no migration/start performed).
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ENV_JSON = REPO / "config" / "environments.json"
AZ_JSON = REPO / "config" / "azure-targets.json"
DEPLOY_SH = REPO / "scripts" / "ops" / "deploy_ersin5_dual_vm.sh"
SETUP_VM1 = REPO / "scripts" / "ops" / "setup_ersin5_vm1_movy.sh"
SETUP_VM2 = REPO / "scripts" / "ops" / "setup_ersin5_vm2_frameworks.sh"
SYSTEMD_DIR = REPO / "scripts" / "monitoring" / "systemd"
RUNBOOK = REPO / "docs" / "reports" / "2026-12-29-ersin5-deployment-runbook.md"

LIVE = "b872f582a5620f8be69ff5f4985208aa69753c11"
CAND = "2a1440ad90951ddeacb7fcb09662bd0de57cbc98"
MAINWT = "8149e75c8671156eb037bdfd95bece5201c32b4e"
INTEGRATION = "379411c404ddeb27afe08e8efd3d506147bb16a1"
TASK_BLOCK = "ersin5_canonical_root_deploy_2026_12_31"

CANONICAL = {
    "shadow_root": "/srv/shadow/prod",
    "repo_root": "/srv/shadow/prod/repo",
    "venv_root": "/srv/shadow/prod/venv",
    "memory_root": "/srv/shadow/prod/data/memory",
    "ipc_root": "/srv/shadow/prod/ipc",
    "runtime_root": "/srv/shadow/prod/runtime",
    "backups_root": "/srv/shadow/prod/backups",
    "tmp_root": "/srv/shadow/prod/tmp",
}

VM1_UNITS = {
    "shadow-movy-orchestrator.service",
    "shadow-rust-controller.service",
    "shadow-otlp-acceptance.service",
    "shadow-otlp-acceptance.timer",
    "shadow-prometheus-exporter.service",
    "shadow-vm1-cross-node-control-bridge.service",
    "shadow-vm1-cross-node-control-bridge.timer",
    "shadow-vm1-cross-node-evidence-transport.service",
    "shadow-vm1-cross-node-evidence-transport.timer",
}
VM2_UNITS = {
    "shadow-parallax-9002.service",
    "shadow-parallax-9005.service",
    "shadow-parallax-9006.service",
    "shadow-dual-solver-smt-racer.service",
    "shadow-leontief-ucb-loop.service",
    "shadow-multi-graph-feedback-daemon.service",
    "shadow-vm2-static-decompile-loop.service",
    "shadow-vm2-cross-node-evidence-transport.service",
    "shadow-vm2-cross-node-evidence-transport.timer",
    "shadow-otlp-acceptance.service",
    "shadow-otlp-acceptance.timer",
    "shadow-prometheus-exporter.service",
}


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class CanonicalRootConfigTest(unittest.TestCase):
    def test_environments_block(self):
        d = _load(ENV_JSON)
        self.assertIn(TASK_BLOCK, d)
        block = d[TASK_BLOCK]
        self.assertEqual(block["task_id"], "ERSIN5-CANONICAL-ROOT-DEPLOY")
        for key, value in CANONICAL.items():
            self.assertEqual(block["canonical_root"][key], value, key)
        self.assertIn("ONLY as a compatibility symlink", block["canonical_root"]["compat_symlink_rule"])
        self.assertIn("never a second canonical root", block["canonical_root"]["compat_symlink_rule"])
        self.assertTrue(block["live_prod_head"].startswith(LIVE))
        self.assertTrue(block["deployment_candidate"].startswith(CAND))
        self.assertIn("NOT deployed", block["deployment_candidate"])
        self.assertTrue(block["deployment_status"].startswith("NOT_DEPLOYED"))
        self.assertTrue(block["integration_candidate_head"].startswith(INTEGRATION))
        self.assertIn(CAND, block["integration_candidate_head"])
        self.assertIn("NOT deployed", block["integration_candidate_head"])
        self.assertEqual(len(block["apply_gates"]), 3)
        self.assertIn("0 PARALLAX", block["role_units"]["basis"])
        self.assertEqual(set(block["role_units"]["vm1"]), VM1_UNITS)
        self.assertEqual(set(block["role_units"]["vm2"]), VM2_UNITS)

    def test_environments_planes_live_head(self):
        d = _load(ENV_JSON)
        planes = d["planes"]
        for plane in ("PRODUCTION_AZURE_PRIMARY", "PRODUCTION_AZURE_SECONDARY"):
            self.assertTrue(planes[plane]["verified_commit"].startswith(LIVE), plane)
            self.assertNotIn("ABSENT, T6 pending", planes[plane]["operational_status"])
            self.assertIn(LIVE, planes[plane]["operational_status"])

    def test_azure_targets_block_and_pointers(self):
        d = _load(AZ_JSON)
        self.assertIn(TASK_BLOCK, d)
        block = d[TASK_BLOCK]
        for key, value in CANONICAL.items():
            self.assertEqual(block["canonical_root"][key], value, key)
        self.assertTrue(block["live_prod_head"].startswith(LIVE))
        self.assertTrue(block["deployment_candidate"].startswith(CAND))
        self.assertTrue(block["deployment_status"].startswith("NOT_DEPLOYED"))
        self.assertIn("role_units", block["role_units_ssot"])
        self.assertTrue(block["integration_candidate_head"].startswith(INTEGRATION))
        self.assertEqual(len(block["apply_gates"]), 3)
        self.assertEqual(block["remotes"]["origin"], "https://github.com/SHADOWBASAR/Shadow1.git")
        self.assertEqual(block["remotes"]["gitlab"], "https://gitlab.com/shadow7780953/Shadow1.git")
        self.assertEqual(block["remotes"]["azure"], "https://dev.azure.com/basarersin5/shadow/_git/shadow")
        # active pointers superseded honestly
        self.assertTrue(d["source_revision"].startswith(LIVE))
        self.assertIn(CAND, d["source_revision"])
        self.assertIn("NOT deployed", d["source_revision"])
        self.assertIn("NOT_DEPLOYED", d["status"])
        self.assertEqual(d["openclaw_worktree_head"], MAINWT)
        self.assertTrue(d["integration_candidate_head"].startswith(INTEGRATION))
        self.assertIn(CAND, d["integration_candidate_head"])
        self.assertIn("NOT deployed", d["integration_candidate_head"])
        self.assertTrue(d["vm"]["verified_commit"].startswith(LIVE))
        self.assertTrue(d["heavy_verifier_vm"]["verified_commit"].startswith(LIVE))
        self.assertIn("LIVE_PKG164", d["vm"]["application_state"])
        self.assertIn("LIVE_PKG164", d["heavy_verifier_vm"]["application_state"])
        old = block["superseded_active_values_2026_12_31"]
        self.assertTrue(old["source_revision"].startswith("0625aec3"))
        self.assertTrue(old["openclaw_worktree_head"].startswith("0625aec3"))

    def test_azure_targets_isolation_and_units(self):
        d = _load(AZ_JSON)
        layers = d["isolation_layers"]
        self.assertEqual(layers["repo_root"], "/srv/shadow/prod/repo")
        self.assertEqual(layers["venv_root"], "/srv/shadow/prod/venv")
        self.assertEqual(layers["runtime_root"], "/srv/shadow/prod/runtime")
        self.assertEqual(layers["backups_root"], "/srv/shadow/prod/backups")
        self.assertIn("/srv/shadow/prod/venv", layers["venv_compat_symlink"])
        self.assertIn("never a second canonical root", layers["venv_compat_symlink"])
        rb = d["runtime_health"]["ersin5_canonical_root_deploy_readback_2026_12_31"]
        self.assertEqual(rb["vm2"]["prod_repo_head"], LIVE)
        self.assertEqual(rb["vm2"]["prod_repo_dirty_files"], 12)
        units = d["systemd_units"]
        self.assertEqual(len(units), 18)
        self.assertIn("shadow-parallax-9002.service", units)
        self.assertNotIn("neo4j.service", units)
        self.assertNotIn("sui-fork-9002.service", units)
        for u in units:
            self.assertTrue((SYSTEMD_DIR / u).is_file(), u)


class DeployScriptContractTest(unittest.TestCase):
    def setUp(self):
        self.t = _text(DEPLOY_SH)

    def test_safety_model(self):
        self.assertIn("set -euo pipefail", self.t)
        self.assertIn('MODE="dry-run"', self.t)
        self.assertIn('if [ "$APPLY" = "1" ]; then MODE="apply"; fi', self.t)
        self.assertIn('if [ "$START" = "1" ]; then MODE="start"; fi', self.t)
        self.assertIn("GETRENNTE Schritte", self.t)
        self.assertIn("--rollback", self.t)
        self.assertIn("DRY-RUN COMPLETE rc=0", self.t)
        self.assertIn('DEPLOY_RB_WOULD_MUTATE="false"', self.t)
        self.assertIn("emit_readback", self.t)
        self.assertIn("deploy-readback-", self.t)

    def test_remote_and_commit_selection(self):
        for url in (
            "https://github.com/SHADOWBASAR/Shadow1.git",
            "https://gitlab.com/shadow7780953/Shadow1.git",
            "https://dev.azure.com/basarersin5/shadow/_git/shadow",
        ):
            self.assertIn(url, self.t)
        self.assertIn('case "$1" in', self.t)
        self.assertIn("nicht den exakten Commit", self.t)
        self.assertIn('cat-file -e "$' + "{COMMIT}" + '^{commit}"', self.t)
        self.assertIn(CAND, self.t)

    def test_gates_owner_rules(self):
        self.assertIn('STAGING_ROOT="$' + "{STAGING_ROOT" + ':-/srv/shadow/staging}"', self.t)
        self.assertIn('CARGO_LOCK_FILE="$' + "{STAGING_ROOT}" + '/.ersin5-cargo.lock"', self.t)
        self.assertIn('flock "$' + "{CARGO_LOCK_FILE}" + '"', self.t)
        self.assertIn("CARGO_INCREMENTAL=0", self.t)
        self.assertIn("RUSTFLAGS='-C debuginfo=0'", self.t)
        self.assertIn("-j2", self.t)
        self.assertIn("bash -n", self.t)
        self.assertIn("tests/test_ersin5_canonical_root_deploy.py", self.t)
        self.assertIn("cargo check --workspace --locked -j2", self.t)

    def test_backup_before_mutation_order(self):
        apply_idx = self.t.index('sudo -n true || die "passwordless sudo')
        readback_idx = self.t.index("APPLY: VM1+VM2 readback gate")
        backup_idx = self.t.index("APPLY: Backup VOR jeder Mutation")
        gates_idx = self.t.index('log "APPLY: Gates im isolierten Staging"')
        promote_idx = self.t.index("if ! promote_repo; then")
        venv_idx = self.t.index("if ! install_canonical_venv; then")
        units_idx = self.t.index("if ! install_units; then")
        self.assertLess(apply_idx, readback_idx)
        self.assertLess(readback_idx, backup_idx)
        self.assertLess(backup_idx, gates_idx)
        self.assertLess(gates_idx, promote_idx)
        self.assertLess(promote_idx, venv_idx)
        self.assertLess(venv_idx, units_idx)

    def test_role_units_from_ssot_and_enable_not_start(self):
        self.assertIn("load_role_units", self.t)
        self.assertIn(TASK_BLOCK, self.t)
        self.assertIn('"$' + "{REPO_ROOT}" + '/scripts/monitoring/systemd/$' + "{u}" + '"', self.t)
        self.assertIn('sudo systemctl enable "$' + "{u}" + '"', self.t)
        self.assertIn("NICHT gestartet", self.t)
        self.assertIn('if [ "$MODE" = "start" ]; then', self.t)

    def test_venv_canonical_and_hash_locking(self):
        self.assertIn('VENV_ROOT="$' + "{SHADOW_ROOT}" + '/venv"', self.t)
        self.assertIn('VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"', self.t)
        self.assertIn("enforce_compat_symlink", self.t)
        self.assertIn("--require-hashes", self.t)
        self.assertIn("not-supported-no-hashed-lockfile", self.t)
        self.assertIn("SHADOW_PIP_HASH_LOCKFILE", self.t)

    def test_fresh_clone_swap_dirty_preserve_and_readback_gate(self):
        self.assertIn("fresh-clone-swap", self.t)
        self.assertIn("SHADOW_DEPLOY_PROMOTE_MODE", self.t)
        self.assertIn("repo-preserved-dirty", self.t)
        self.assertIn("existing-clean", self.t)
        self.assertIn("Dirty-Preserve", self.t)
        self.assertNotIn("git clean", self.t)
        self.assertNotIn("git reset", self.t)
        self.assertNotIn("checkout -- .", self.t)
        self.assertIn("cross_vm_readback", self.t)
        self.assertIn("SHADOW_CROSS_NODE_SSH_KEY", self.t)
        self.assertIn("shadow_cross_node_ed25519", self.t)
        self.assertIn("10.41.1.4", self.t)
        self.assertIn("10.40.1.4", self.t)

    @unittest.skipIf(shutil.which("bash") is None, "bash not available")
    def test_bash_syntax(self):
        probe = subprocess.run(["bash", "-c", "echo ok"], capture_output=True, text=True, timeout=60)
        if probe.returncode != 0 or "WSL" in (probe.stderr or ""):
            self.skipTest("bash present but not functional (broken WSL relay); native run on VM2 required")
        for sh in (DEPLOY_SH, SETUP_VM1, SETUP_VM2):
            proc = subprocess.run(
                ["bash", "-n", str(sh)], capture_output=True, text=True, timeout=120
            )
            self.assertEqual(proc.returncode, 0, "bash -n failed for " + str(sh) + ": " + proc.stderr)


class SetupScriptsCanonicalTest(unittest.TestCase):
    def test_vm1_script(self):
        t = _text(SETUP_VM1)
        self.assertIn('SHADOW_ROOT="/srv/shadow/prod"', t)
        self.assertIn('REPO="$' + "{SHADOW_ROOT}" + '/repo"', t)
        self.assertIn('VENV_DIR="$' + "{SHADOW_ROOT}" + '/venv"', t)
        self.assertIn('VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"', t)
        self.assertIn('ln -s "$' + "{VENV_DIR}" + '" "$' + "{VENV_COMPAT_LINK}" + '"', t)
        self.assertIn('RUN_ROOT="$' + "{SHADOW_ROOT}" + '/runtime/ersin5-vm1-movy"', t)
        self.assertIn('MOVY_CARGO_LOCK_SHA_EXPECTED="c6c4b9e08f8a83815d6650df82905bc624d1557acbb26f8f8a79c4e1e6f33a92"', t)
        self.assertIn('[[ -f "$' + "{REPO}" + '/pyproject.toml" ]]', t)
        self.assertNotIn('VENV_DIR="/srv/shadow/venvs/shadow"', t)
        self.assertNotIn("REPO=" + '"' + "/srv/shadow/staging/", t)
        self.assertIn('install "$' + "{PYBUILD_DIR}" + '[graph,test]"', t)
        self.assertNotIn("pip install -e ", t)

    def test_vm2_script(self):
        t = _text(SETUP_VM2)
        self.assertIn('SHADOW_ROOT="/srv/shadow/prod"', t)
        self.assertIn('REPO="$' + "{SHADOW_ROOT}" + '/repo"', t)
        self.assertIn('VENV="$' + "{SHADOW_ROOT}" + '/venv"', t)
        self.assertIn('VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"', t)
        self.assertIn('ln -s "$VENV" "$VENV_COMPAT_LINK"', t)
        self.assertIn('LOGDIR="$' + "{RUNTIME_DIR}" + '/setup-logs"', t)
        self.assertIn('BASE = "/srv/shadow/prod/runtime/setup-logs"', t)
        self.assertIn('"repo": "/srv/shadow/prod/repo"', t)
        self.assertIn('[[ ! -d "$REPO" ]]', t)
        self.assertNotIn('VENV="/srv/shadow/venvs/shadow"', t)
        self.assertNotIn("REPO=" + '"' + "/srv/shadow/staging/", t)
        self.assertIn('install "$' + 'PYBUILD_DIR' + '[graph,test]"', t)
        self.assertNotIn("pip install -e ", t)
        self.assertIn('SKRY_VENV="/srv/shadow/venvs/skry"', t)
        self.assertIn("KEIN zweiter kanonischer App-Venv", t)


class SystemdUnitsCanonicalTest(unittest.TestCase):
    def test_units_canonical_paths(self):
        services = sorted(SYSTEMD_DIR.glob("*.service"))
        self.assertEqual(len(services), 14)  # 14 .service templates + 4 .timer templates = 18 canonical unit files
        for unit in services:
            t = _text(unit)
            self.assertNotIn("/srv/shadow/venvs/shadow", t)
            for m in re.finditer(r"/srv/shadow/(?!prod\b)", t):
                self.fail("non-canonical /srv/shadow path in " + unit.name)
            for line in t.splitlines():
                if line.startswith(("ExecStart=", "ExecStartPost=")) and "python3" in line:
                    self.assertIn("/srv/shadow/prod/venv/bin/python3", unit.name + ":" + line)

    def test_role_unit_files_exist(self):
        for u in sorted(VM1_UNITS | VM2_UNITS):
            self.assertTrue((SYSTEMD_DIR / u).is_file(), u)


class RunbookFactsTest(unittest.TestCase):
    def test_runbook_documents_contract(self):
        t = _text(RUNBOOK)
        self.assertIn(LIVE, t)
        self.assertIn(CAND, t)
        self.assertIn(INTEGRATION, t)
        self.assertIn(MAINWT, t)
        self.assertIn("VM1 = 0 PARALLAX", t)
        self.assertIn("PARALLAX :9002/:9005/:9006 ausschließlich VM2", t)
        self.assertIn("Fresh-Clone-Swap", t)
        self.assertIn("Dirty Preserve", t)
        self.assertIn("SSH/IMDS/git", t)
        self.assertIn("Apply-Gates", t)
        self.assertIn("SHADOW_ROOT=/srv/shadow/prod", t)
        self.assertIn("/srv/shadow/prod/venv", t)
        self.assertIn("/srv/shadow/prod/backups", t)
        self.assertIn("deploy_ersin5_dual_vm.sh", t)
        self.assertIn("/srv/shadow/venvs/shadow", t)
        self.assertIn("Kompatibilit", t)
        self.assertIn("Dry-Run", t)
        self.assertIn("--apply", t)
        self.assertIn("--start", t)
        self.assertIn("--rollback", t)
        self.assertIn(".ersin5-cargo.lock", t)
        self.assertIn("nicht durchgef", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
