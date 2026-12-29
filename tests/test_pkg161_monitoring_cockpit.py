"""PKG161 Stage D — Tests für das Fünf-Sichten-Monitoring-Cockpit.

Vertrag (Masterplan 2026-12-28 22:18 CET, Abschnitt 3):
- Sicht 1: Protokoll-/Paket-/Upgrade-Matrix (dynamisch aus Registry).
- Sicht 2: 10 Movy-Subcommands + 7 orthogonale Frameworks.
- Sicht 3: Invarianten-Loop, 8-Stufen-Seed-Trichter, Bus & Math,
  8 Graphen-Stores + 5 Knowledge-Stores (kanonisch /srv/shadow/prod/data/memory).
- Sicht 4: ACTIVE_IN_LOOP vs ZERO_EFFECT aus AST + Runtime-Heartbeats
  (Dateipräsenz allein ist keine Aktivität).
- Sicht 5: E1/E2/E3 4-Zeugen-Funnel.

Null-Semantik: missing/offline wird NIE als gemessene Null exportiert.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

_EXPORTER = REPO_ROOT / "scripts" / "monitoring" / "shadow_prometheus_exporter.py"
_spec = importlib.util.spec_from_file_location("pkg161_cockpit_exporter", _EXPORTER)
exporter = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(exporter)

from scripts.ops import shadow_overwatch_status as overwatch  # noqa: E402


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture()
def cockpit_env(tmp_path: Path):
    """Fixture-Umgebung mit echten Quell-Dateien (keine Stub-Samples im Code)."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    registry = tmp_path / "reg.json"
    _write_json(registry, {
        "total_shared_objects": 22,
        "packages": [
            {"protocol": "cetus_clmm", "modules_count": 12},
            {"protocol": "momentum", "modules_count": 3},
        ],
    })
    _write_json(ipc / "protocol_scan_status.json", {
        "protocols": {
            "cetus_clmm": {
                "modules_discovered": 12,
                "revela_decompiled_v6": 5,
                "disassembled_v7": 5,
                "upgrade_edges_v1_v2": 2,
                "shared_objects_hydrated": 4,
                "active_frameworks_scanning": 3,
                "coverage_high_water_bps": 950,
                "scanned_at": time.time() - 10,
            }
        }
    })
    _write_json(ipc / "framework_heartbeats.json", {
        "movy_fuzz": {
            "active_pids": 2,
            "rss_bytes": 34359738368,
            "cpu_pct": 380.0,
            "runs_total": 13,
            "exec_per_sec": 4.2,
            "errors_total": 0,
            "timeouts_total": 0,
            "last_exit_code": 0,
            "updated_at": time.time(),
        },
        "skry_datalog": {
            "active_pids": 0,
            "runs_total": 5,
            "updated_at": time.time() - 10_000,
        },
    })
    _write_json(ipc / "invariant_pipeline_status.json", {
        "invariants_synthesized_total": 7,
        "invariants_compiled_ok": 5,
        "invariants_refuted_by_smt_or_prover": 1,
        "guard_inversions_injected_to_movy": 4,
        "quarantine_specs_skipped": 0,
    })
    _write_json(ipc / "seed_admission_funnel.json", {
        "stages": {stage: idx + 1 for idx, stage in enumerate(exporter.COCKPIT_SEED_FUNNEL_STAGES)}
    })
    _write_json(ipc / "loop_bus_status.json", {
        "ipc_framework_observations_total": 120,
        "ipc_movy_control_generations_consumed": 9,
        "leontief_ucb1_generation_seq": 42,
        "bandit_persistent_pulls_total": 300,
        "thompson_active_workers": 0,
        "exploration_reserve_ratio_actual": 0.15,
        "jetson_prior_blend_mismatch_total": 0,
    })
    memory = tmp_path / "srv" / "shadow" / "prod" / "data" / "memory"
    memory.mkdir(parents=True)
    _write_json(memory / "graph_store_depth.json", {"ladybugdb": 54964, "sophia_iii": 120161})
    knowledge = tmp_path / "srv" / "shadow" / "prod" / "data" / "knowledge_stores"
    for store in exporter.COCKPIT_KNOWLEDGE_STORES:
        (knowledge / store).mkdir(parents=True)
    ast_index = tmp_path / "ast.json"
    _write_json(ast_index, {
        "rust_controller_modules": [
            {"path": "rust_controller/src/monitor.rs"},
            {"path": "rust_controller/src/wired_but_silent.rs"},
            {"path": "rust_controller/src/ghost.rs"},
        ],
        "bound_local_crates": [
            {"crate_name": "shadow-graph-model", "bound_in_rust_controller": True},
            {"crate_name": "shadow-unbound", "bound_in_rust_controller": False},
        ],
        "movy_crates": [{"crate_name": "movy"}],
        "python_core_workflow": [{"path": "src/sui_audit_workflow/engine.py"}],
        "python_edge_memory": [],
        "python_quality_atlas": [],
        "call_edges": [{"caller": "rust_controller/src/wired_but_silent.rs"}],
    })
    _write_json(ipc / "module_runtime_heartbeats.json", {
        "rust_controller/src/monitor.rs": {"invocations": 9, "outputs": 4}
    })
    _write_json(ipc / "evidence_funnel.json", {
        "totals": {
            "e1_candidates_total": 7,
            "gate_a_real_bytecode_passed": 2,
            "rejected_rule8_rule9_fps": 3,
            "verified_e2_total": 0,
            "verified_e3_bounty_ready_total": 0,
        },
        "clusters": {"A1": {"e1_candidates_total": 3, "verified_e2_total": 0}},
    })
    return {
        "ipc_dir": str(ipc),
        "registry_path": str(registry),
        "memory_dir": str(memory),
        "ast_index_path": str(ast_index),
    }


def _series(lines):
    """Metric name -> list of (labels, value) ohne HELP/TYPE-Zeilen."""
    out = {}
    for line in lines:
        if not line or line.startswith("#"):
            continue
        name, rest = line.split(" ", 1)
        labels = ""
        if "{" in name:
            name, labels = name.split("{", 1)
            labels = "{" + labels
        out.setdefault(name, []).append((labels, float(rest)))
    return out


def _metrics_text(cockpit_env):
    return exporter.get_cockpit_metrics_lines(**cockpit_env)


class TestSicht1ProtokollMatrix:
    def test_dynamische_protokolle_aus_registry(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        modules = dict(series["shadow_cockpit_protocol_modules_discovered"])
        assert modules['{protocol="cetus_clmm"}'] == 12.0
        assert modules['{protocol="momentum"}'] == 3.0

    def test_keine_starre_zielliste(self, cockpit_env, tmp_path):
        # Ein Protokoll, das nur in der (Fixture-)Registry existiert, muss
        # auftauchen; hartcodierte Namen dürfen die Sicht bestimmen.
        reg = tmp_path / "reg2.json"
        _write_json(reg, {"packages": [{"protocol": "exotisches_neues_proto", "modules_count": 1}]})
        env = dict(cockpit_env, registry_path=str(reg))
        series = _series(_metrics_text(env))
        assert any("exotisches_neues_proto" in labels for labels, _ in series["shadow_cockpit_protocol_modules_discovered"])

    def test_scan_felder_und_scan_alter(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        assert series["shadow_cockpit_protocol_revela_decompiled_v6"]
        assert series["shadow_cockpit_protocol_upgrade_edges_v1_v2"]
        assert series["shadow_cockpit_protocol_last_scan_age_secs"]

    def test_scan_fehlt_wird_nicht_als_null_gemeessen(self, cockpit_env):
        # momentum hat keinen Scan-Eintrag: missing-Indikator statt 0.
        lines = _metrics_text(cockpit_env)
        series = _series(lines)
        assert any('protocol="momentum"' in labels for labels, _ in series["shadow_cockpit_protocol_scan_missing"])
        for name in ("shadow_cockpit_protocol_revela_decompiled_v6",
                     "shadow_cockpit_protocol_last_scan_age_secs"):
            assert not any('protocol="momentum"' in labels for labels, _ in series.get(name, []))

    def test_registry_fehlt_ganz(self, tmp_path):
        lines = exporter.get_cockpit_view1_lines(registry_path=str(tmp_path / "gibt_es_nicht.json"))
        series = _series(lines)
        assert series["shadow_cockpit_view_missing"]
        assert "shadow_cockpit_registry_packages_total" not in series


class TestSicht2FrameworkHealth:
    def test_alle_10_movy_subcommands(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        for fw in exporter.COCKPIT_MOVY_SUBCOMMANDS:
            assert any(f'framework="{fw}"' in labels
                       for fam in ("shadow_cockpit_framework_source_missing",
                                   "shadow_cockpit_framework_offline",
                                   "shadow_cockpit_framework_offline",
                                   "shadow_cockpit_framework_active_pids")
                       for labels, _ in series.get(fam, [])), fw

    def test_alle_7_orthogonalen_frameworks(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        for fw in exporter.COCKPIT_ORTHOGONAL_FRAMEWORKS:
            assert any(f'framework="{fw}"' in labels
                       for fam in ("shadow_cockpit_framework_source_missing",
                                   "shadow_cockpit_framework_offline",
                                   "shadow_cockpit_framework_active_pids")
                       for labels, _ in series.get(fam, [])), fw

    def test_exakte_frameworkzahl_10_plus_7(self):
        assert len(exporter.COCKPIT_MOVY_SUBCOMMANDS) == 10
        assert len(exporter.COCKPIT_ORTHOGONAL_FRAMEWORKS) == 7

    def test_live_heartbeat_werte(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        rss = dict(series["shadow_cockpit_framework_rss_bytes"])
        assert rss['{framework="movy_fuzz"}'] == 34359738368.0
        runs = dict(series["shadow_cockpit_framework_runs_total"])
        assert runs['{framework="movy_fuzz"}'] == 13.0

    def test_offline_heartbeat_kein_live_wert(self, cockpit_env):
        # skry_datalog: Heartbeat vorhanden, aber stale und 0 PIDs ->
        # offline-Indikator, keine aktiven Live-Werte.
        series = _series(_metrics_text(cockpit_env))
        assert any('framework="skry_datalog"' in labels
                   for labels, _ in series["shadow_cockpit_framework_offline"])
        assert not any('framework="skry_datalog"' in labels
                       for labels, _ in series.get("shadow_cockpit_framework_rss_bytes", []))

    def test_fehlende_quelle_nicht_null(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        assert any('framework="movy_test"' in labels
                   for labels, _ in series["shadow_cockpit_framework_source_missing"])
        for name in ("shadow_cockpit_framework_runs_total",
                     "shadow_cockpit_framework_active_pids"):
            assert not any('framework="movy_test"' in labels for labels, _ in series.get(name, []))


class TestSicht3LoopFunnelBusGraphsStores:
    def test_invarianten_loop(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        assert series["shadow_cockpit_invariants_synthesized_total"][0][1] == 7.0
        assert series["shadow_cockpit_quarantine_specs_skipped"][0][1] == 0.0  # gemessene 0

    def test_8_stufen_seed_trichter_komplett(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        stages = {labels for labels, _ in series["shadow_cockpit_seed_funnel_stage_total"]}
        for stage in exporter.COCKPIT_SEED_FUNNEL_STAGES:
            assert any(stage in labels for labels in stages), stage

    def test_bus_und_math(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        assert series["shadow_cockpit_ipc_framework_observations_total"][0][1] == 120.0
        assert series["shadow_cockpit_leontief_ucb1_generation_seq"][0][1] == 42.0

    def test_graph_stores_und_knowledge_stores(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        rows = dict(series["shadow_cockpit_graph_store_rows"])
        assert rows['{store="ladybugdb"}'] == 54964.0
        assert rows['{store="sophia_iii"}'] == 120161.0
        missing = {labels for labels, _ in series["shadow_cockpit_graph_store_missing"]}
        assert any('store="neo4j_7687"' in labels for labels in missing)
        present = {labels for labels, _ in series["shadow_cockpit_knowledge_store_dir_present"]}
        for store in exporter.COCKPIT_KNOWLEDGE_STORES:
            assert any(store in labels for labels in present), store

    def test_8_graphen_und_5_stores_deklarationen(self):
        assert len(exporter.COCKPIT_GRAPH_STORES) == 8
        assert len(exporter.COCKPIT_KNOWLEDGE_STORES) == 5

    def test_quelle_fehlt_view_missing(self, tmp_path):
        lines = exporter.get_cockpit_view3_lines(ipc_dir=str(tmp_path))
        series = _series(lines)
        views = {labels for labels, _ in series["shadow_cockpit_view_missing"]}
        for view in ("3-invariants", "3-seed-funnel", "3-bus-math"):
            assert any(view in labels for labels in views), view


class TestSicht4ModulWiring:
    def test_active_in_loop_nur_mit_heartbeat(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        wiring = series["shadow_cockpit_module_wiring_status"]
        statuses = {(labels, value) for labels, value in wiring}
        assert any('module="rust_controller/src/monitor.rs"' in labels
                   and 'status="active_in_loop"' in labels
                   for labels, _ in statuses)

    def test_dateipraesenz_allein_ist_keine_aktivitaet(self, cockpit_env):
        # wired_but_silent: AST + Call-Edge vorhanden, aber KEIN Heartbeat
        # -> zero_effect, niemals active_in_loop.
        series = _series(_metrics_text(cockpit_env))
        wiring = dict(series["shadow_cockpit_module_wiring_status"])
        assert wiring['{layer="rust_controller",module="rust_controller/src/wired_but_silent.rs",status="zero_effect"}'] == 1.0
        assert not any('module="rust_controller/src/wired_but_silent.rs"' in labels
                       and 'status="active_in_loop"' in labels
                       for labels, _ in series["shadow_cockpit_module_wiring_status"])
        # ghost.rs: weder Heartbeat noch Call-Edge -> unreferenced.
        assert wiring['{layer="rust_controller",module="rust_controller/src/ghost.rs",status="unreferenced"}'] == 1.0

    def test_layer_counts_aus_ast(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        totals = dict(series["shadow_cockpit_modules_total"])
        assert totals['{layer="rust_controller"}'] == 3.0
        assert totals['{layer="bound_crates"}'] == 1.0  # nur bound_in_rust_controller=True
        assert totals['{layer="movy_crates"}'] == 1.0
        assert totals['{layer="python"}'] == 1.0

    def test_heartbeats_fehlen_kein_active_claim(self, tmp_path, cockpit_env):
        ast_path = cockpit_env["ast_index_path"]
        lines = exporter.get_cockpit_view4_lines(ast_index_path=ast_path, ipc_dir=str(tmp_path / "leer"))
        series = _series(lines)
        assert any('view="4-heartbeats"' in labels
                   for labels, _ in series["shadow_cockpit_view_missing"])
        assert "shadow_cockpit_modules_active_in_loop" not in series or all(
            value == 0.0 for _, value in series["shadow_cockpit_modules_active_in_loop"]
        )


class TestSicht5EvidenzFunnel:
    def test_funnel_werte(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        assert series["shadow_cockpit_e1_candidates_total"][0][1] == 7.0
        assert series["shadow_cockpit_verified_e2_total"][0][1] == 0.0  # ehrlich gemessen
        assert series["shadow_cockpit_verified_e3_bounty_ready_total"][0][1] == 0.0
        assert any('cluster="A1"' in labels for labels, _ in series["shadow_cockpit_e1_candidates_total"])

    def test_quelle_fehlt_kein_e_behauptung(self, tmp_path):
        lines = exporter.get_cockpit_view5_lines(ipc_dir=str(tmp_path))
        series = _series(lines)
        assert series["shadow_cockpit_view_missing"]
        assert "shadow_cockpit_verified_e2_total" not in series
        assert "shadow_cockpit_verified_e3_bounty_ready_total" not in series


class TestPfadUndVertragsInvarianten:
    def test_kanonischer_prod_memory_pfad(self):
        assert exporter.COCKPIT_PROD_MEMORY_DIR == "/srv/shadow/prod/data/memory"

    def test_keine_altpfade_im_cockpit(self):
        src = _EXPORTER.read_text(encoding="utf-8")
        cockpit = src[src.index("PKG161 Stage D"):src.index("def get_metrics_text():", src.index("PKG161 Stage D"))]
        assert "/opt/shadow/current" not in cockpit
        assert "kuzu_db" not in cockpit
        assert "MOVY_TARGETS" not in cockpit
        assert "CANONICAL_PROTOCOLS_17" not in cockpit

    def test_ladybug_store_name(self):
        assert exporter.COCKPIT_LADYBUG_STORE_NAME == "ladybug_cpg_v27.lbug"

    def test_prometheus_textformat_gueltig(self, cockpit_env):
        lines = _metrics_text(cockpit_env)
        # HELP und TYPE je Familie jeweils genau einmal (getrennt betrachtet,
        # damit die TYPE-Deklaration nicht durch Dedupe verloren geht).
        seen = set()
        for line in lines:
            if line.startswith("# HELP ") or line.startswith("# TYPE "):
                parts = line.split(" ", 3)
                key = (parts[1], parts[2])
                assert key not in seen, f"duplicate HELP/TYPE declaration: {key}"
                seen.add(key)
        # Keine doppelten Sample-Serien.
        samples = [line for line in lines if line and not line.startswith("#")]
        assert len(samples) == len(set(samples))

    def test_get_metrics_text_enthaelt_cockpit_additiv(self):
        # Legacy-Familien bleiben erhalten (additive Implementierung).
        text = exporter.get_metrics_text()
        assert "shadow_movy_status" in text
        assert "shadow_cockpit_view_missing" in text


class TestOverwatchCockpit:
    def test_snapshot_5_sichten_und_null_semantik(self, cockpit_env):
        report = overwatch.collect_monitoring_cockpit(
            REPO_ROOT,
            ipc_dir=cockpit_env["ipc_dir"],
            memory_dir=cockpit_env["memory_dir"],
            registry_path=cockpit_env["registry_path"],
            ast_index_path=cockpit_env["ast_index_path"],
        )
        assert report["ok"] is True
        views = report["views"]
        assert len(views) == 5
        assert views["1_protocol_package_upgrade_matrix"]["status"] == "ok"
        assert views["1_protocol_package_upgrade_matrix"]["registry_packages_total"] == 2
        assert views["2_framework_health"]["status"] == "ok"
        assert views["4_module_wiring_active_vs_zero_effect"]["status"] == "ok"
        assert views["5_e1_e2_e3_evidence_funnel"]["verified_e2_total"] == 0

    def test_offline_report_enthaelt_cockpit(self):
        report = overwatch.collect_offline_ci_report()
        cockpit = report.get("monitoring_cockpit")
        assert isinstance(cockpit, dict) and "views" in cockpit

    def test_markdown_rendert_cockpit(self, cockpit_env):
        report = overwatch.collect_offline_ci_report()
        md = overwatch.render_markdown_summary(report)
        assert "Monitoring Cockpit (PKG161 Stage D, 5 Sichten)" in md


class TestSicht2StaleHeartbeatAntiFP:
    """PKG161-REREVIEW: Stale Heartbeats duerfen niemals Live-Werte exportieren."""

    def test_stale_heartbeat_mit_active_pids_exportiert_keine_live_werte(self, tmp_path):
        # Stales Heartbeat behauptet active_pids=2 und RSS - das darf NIE
        # als live exportiert werden; stattdessen offline-Indikator.
        ipc = tmp_path / "ipc"
        ipc.mkdir()
        _write_json(ipc / "framework_heartbeats.json", {
            "movy_test": {
                "active_pids": 2,
                "rss_bytes": 34359738368,
                "cpu_pct": 250.0,
                "exec_per_sec": 9.9,
                "last_exit_code": 0,
                "runs_total": 4,
                "updated_at": time.time() - 10_000,
            }
        })
        series = _series(exporter.get_cockpit_view2_lines(ipc_dir=str(ipc)))
        assert any('framework="movy_test"' in labels
                   for labels, _ in series["shadow_cockpit_framework_offline"])
        for name in ("shadow_cockpit_framework_active_pids",
                     "shadow_cockpit_framework_rss_bytes",
                     "shadow_cockpit_framework_cpu_pct",
                     "shadow_cockpit_framework_exec_per_sec"):
            assert not any('framework="movy_test"' in labels
                           for labels, _ in series.get(name, [])), name
        runs = dict(series["shadow_cockpit_framework_runs_total"])
        assert runs['{framework="movy_test"}'] == 4.0

    def test_proc_evidenz_gilt_unabhaengig_vom_stalen_heartbeat(self, tmp_path, monkeypatch):
        # Frische /proc-Evidenz ist Live-Snapshot und darf separat gelten,
        # auch wenn das Heartbeat stale ist (kein offline-Fake-Verdikt).
        ipc = tmp_path / "ipc"
        ipc.mkdir()
        _write_json(ipc / "framework_heartbeats.json", {
            "movy_test": {
                "active_pids": 2,
                "rss_bytes": 111,
                "updated_at": time.time() - 10_000,
            }
        })
        monkeypatch.setattr(
            exporter,
            "_cockpit_live_proc_evidence",
            lambda: {"movy_test": {"active_pids": 3, "rss_bytes": 456}},
        )
        series = _series(exporter.get_cockpit_view2_lines(ipc_dir=str(ipc)))
        pids = dict(series["shadow_cockpit_framework_active_pids"])
        rss = dict(series["shadow_cockpit_framework_rss_bytes"])
        assert pids['{framework="movy_test"}'] == 3.0
        assert rss['{framework="movy_test"}'] == 456.0
        assert not any('framework="movy_test"' in labels
                       for labels, _ in series.get("shadow_cockpit_framework_offline", []))

    def test_frisches_heartbeat_liefert_live_werte_weiterhin(self, cockpit_env):
        series = _series(_metrics_text(cockpit_env))
        pids = dict(series["shadow_cockpit_framework_active_pids"])
        assert pids['{framework="movy_fuzz"}'] == 2.0


class TestSicht2ProzesserkennungTokenExakt:
    """PKG161-REREVIEW: movy sui fuzz-one darf nicht zusatzlich movy_fuzz zaehlen."""

    def test_fuzz_one_ohne_doppelzaehlung(self):
        argv = ["movy", "sui", "fuzz-one", "--trace", "-o", "out"]
        assert exporter._cockpit_classify_proc(argv) == ["movy_fuzz_one_trace"]

    def test_echtes_fuzz_wird_erkannt(self):
        argv = ["movy", "sui", "fuzz", "--rpc", "127.0.0.1:9005", "-o", "out"]
        assert exporter._cockpit_classify_proc(argv) == ["movy_fuzz"]

    def test_fuzz_und_fuzz_one_nebeneinander_getrennt(self):
        fuzz = exporter._cockpit_classify_proc(["movy", "sui", "fuzz", "-o", "a"])
        fuzz_one = exporter._cockpit_classify_proc(["movy", "sui", "fuzz-one", "--trace"])
        assert fuzz == ["movy_fuzz"] and fuzz_one == ["movy_fuzz_one_trace"]

    def test_weitere_subcommands_und_frameworks_exakt(self):
        assert exporter._cockpit_classify_proc(
            ["movy", "sui", "test", "--object-mapping"]
        ) == ["movy_test"]
        assert exporter._cockpit_classify_proc(
            ["movy", "replay-seed", "--trace", "seed.bcs"]
        ) == ["movy_replay_seed_trace"]
        assert exporter._cockpit_classify_proc(
            ["/usr/local/bin/skry", "--facts", "facts.dl"]
        ) == ["skry_datalog"]
        assert exporter._cockpit_classify_proc(
            ["sui-prover-bin", "-p", "prover_specs/target_bound.spec"]
        ) == ["sui_prover_boogie"]
        assert exporter._cockpit_classify_proc(
            ["z3", "-smt2", "query.smt2"]
        ) == ["triple_smt_z3_cvc5_bitwuzla"]

    def test_unbekannter_prozess_wird_nicht_klassifiziert(self):
        assert exporter._cockpit_classify_proc(["python3", "unrelated.py"]) == []
        assert exporter._cockpit_classify_proc([]) == []

class TestCodeRabbitTriageRegressions:
    """PKG161-CODERABBIT-TRIAGE: Negativtests zu den validen Findings."""

    def test_nichtendliche_messwerte_werden_omittiert(self, tmp_path):
        # inf/nan Messwerte duerfen nie als Prometheus-Sample (inf/NaN)
        # durchsickern; sie gelten als fehlend.
        ipc = tmp_path / "ipc"
        ipc.mkdir()
        _write_json(ipc / "framework_heartbeats.json", {
            "movy_fuzz": {
                "active_pids": 2,
                "rss_bytes": float("inf"),
                "cpu_pct": float("nan"),
                "runs_total": 5,
                "updated_at": time.time(),
            }
        })
        raw_lines = exporter.get_cockpit_view2_lines(ipc_dir=str(ipc))
        sample_values = [line.rsplit(" ", 1)[1] for line in raw_lines
                         if line and not line.startswith("#")]
        for value in sample_values:
            assert value.lower() not in ("inf", "-inf", "nan", "infinity", "-infinity")
        series = _series(raw_lines)
        pids = dict(series["shadow_cockpit_framework_active_pids"])
        assert pids['{framework="movy_fuzz"}'] == 2.0
        assert not any('framework="movy_fuzz"' in labels
                       for labels, _ in series.get("shadow_cockpit_framework_rss_bytes", []))
        assert not any('framework="movy_fuzz"' in labels
                       for labels, _ in series.get("shadow_cockpit_framework_cpu_pct", []))

    def test_inf_zeitstempel_gilt_als_stale(self, tmp_path):
        ipc = tmp_path / "ipc"
        ipc.mkdir()
        _write_json(ipc / "framework_heartbeats.json", {
            "movy_fuzz": {
                "active_pids": 2,
                "rss_bytes": 1000,
                "updated_at": float("inf"),
            }
        })
        series = _series(exporter.get_cockpit_view2_lines(ipc_dir=str(ipc)))
        assert any('framework="movy_fuzz"' in labels
                   for labels, _ in series["shadow_cockpit_framework_offline"])
        assert not any('framework="movy_fuzz"' in labels
                       for labels, _ in series.get("shadow_cockpit_framework_active_pids", []))

    def test_type_deklaration_bleibt_nach_dedupe_erhalten(self, cockpit_env):
        # HELP zuerst, TYPE danach: TYPE darf durch Dedupe nicht verschwinden.
        lines = _metrics_text(cockpit_env)
        help_metrics = {line.split(" ", 3)[2] for line in lines if line.startswith("# HELP ")}
        type_metrics = {line.split(" ", 3)[2] for line in lines if line.startswith("# TYPE ")}
        sample_metrics = {line.split("{", 1)[0].split(" ", 1)[0]
                          for line in lines if line and not line.startswith("#")}
        assert sample_metrics <= help_metrics
        assert sample_metrics <= type_metrics

    def test_mehrdeutiger_stamm_markiert_kein_fremdes_modul_aktiv(self, tmp_path):
        # Heartbeat nur fuer mission_filter/mod.rs: der Stamm "mod" ist
        # mehrdeutig (auch storage_router/mod.rs) und darf KEIN anderes
        # Modul als active_in_loop markieren.
        ipc = tmp_path / "ipc"
        ipc.mkdir()
        ast_index = tmp_path / "ast.json"
        _write_json(ast_index, {
            "rust_controller_modules": [
                {"path": "rust_controller/src/mission_filter/mod.rs"},
                {"path": "rust_controller/src/storage_router/mod.rs"},
            ],
            "bound_local_crates": [],
            "movy_crates": [],
            "python_core_workflow": [],
            "call_edges": [],
        })
        _write_json(ipc / "module_runtime_heartbeats.json", {
            "rust_controller/src/mission_filter/mod.rs": {"invocations": 7, "outputs": 2}
        })
        series = _series(exporter.get_cockpit_view4_lines(
            ast_index_path=str(ast_index), ipc_dir=str(ipc)))
        wiring = series["shadow_cockpit_module_wiring_status"]
        assert any('module="rust_controller/src/mission_filter/mod.rs"' in labels
                   and 'status="active_in_loop"' in labels
                   for labels, _ in wiring)
        assert not any('module="rust_controller/src/storage_router/mod.rs"' in labels
                       and 'status="active_in_loop"' in labels
                       for labels, _ in wiring)

    def test_multi_graph_feedback_status_ist_numerisches_sample(self, tmp_path):
        # Kein JSON-Objekt als Sample-Wert; numerisch 0/1/2.
        ipc = tmp_path / "ipc"
        ipc.mkdir()
        status_path = ipc / "multi_graph_feedback_status.json"
        _write_json(status_path, {"status": "ok"})
        out = []
        exporter._append_multi_graph_feedback_metrics(out, status_path=status_path)
        line = [l for l in out if l.startswith("shadow_multi_graph_feedback_status_status")][0]
        assert line.split(" ")[-1] in ("0", "1", "2")
        assert "{" not in line



