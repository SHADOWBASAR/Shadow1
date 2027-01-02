"""PKG-159 Movy-Funktions- und Commit-Inventur — Regressionstests.

Reconciled nach PKG-159-P0 (2026-12-27): Die Inventur wurde an den tatsächlich
implementierten Endstand angeglichen. Die früheren pauschalen
CheatScenario-Dormant-Assertions sind durch aktive, quell- und laufzeitgebundene
Verträge ersetzt; Negativtests bleiben für alles, was weiterhin ehrlich fehlt.

Bounded, read-only scope (kein Netzwerk, keine DB, keine VM, kein Mainnet):
* E1-Quellverträge am HEAD: 10 Movy-Blatt-Subcommands, --extra-sources-Kette,
  movy_control-Leser/Collector, TreeTracer-Stack, 7 Oracles, Static-Detektoren;
* PKG-159-P0-Nativstand: cheats/scenario.rs implementiert fünf echte Natives
  (share_object_impl, end_transaction, most_recent_id_shared, was_taken_shared,
  take_by_id) plus drei reine Kernfunktionen und Fehler-Taxonomie;
  movy/src/main.rs trägt #[command(name = "movy", version)] für `movy --version`;
* Ehrliche Negativverträge (bleiben Rot, bis echte Implementierung sie dreht):
  cheats/mod.rs Registrierung (all_cheates) und der exec.rs-Chain-Hook sind
  weiterhin nur Kommentare; cheats.move (CheatScenario/next_tx/later_epoch/
  take_shared als Move-Wrapper) und cheats/ctx.rs (new_tx_context) bleiben
  dormant; `later_ms` existiert in keiner Upstream-API und hat keine
  Rust-Deklaration; next_tx/later_epoch sind nur in der sui-Framework-
  Teststdlib (test_scenario.move) live;
* Laufzeitgebundene Verträge: die nativen Cargo-Beweise (cargo test -p movy-sui
  / -p movy, cargo check --locked) laufen im PKG-159-P0-Container und werden
  im Bericht mit echten Exit-Codes dokumentiert — hier wird nur ihr
  Vertragsgerüst (Testdatei, Testfunktionen, Berichtsmarker) geprüft.

Zeilenanker brechen absichtlich bei künftigen Quelländerungen — dann ist die
Inventur neu zu erzeugen, nicht der Test anzupassen.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MOVY_ROOT = REPO_ROOT / "external_frameworks" / "movy"
CRATES = MOVY_ROOT / "crates"
REPORT = REPO_ROOT / "docs" / "reports" / "2026-12-27-pkg159-movy-function-and-commit-inventory.md"
SCENARIO = CRATES / "movy-sui" / "src" / "cheats" / "scenario.rs"
SCENARIO_TESTS = CRATES / "movy-sui" / "tests" / "cheats_scenario_contract.rs"
MOVY_MAIN = CRATES / "movy" / "src" / "main.rs"

HEAD_COMMIT = "de3307f63c5d376ec8a4f048bd967a17903d1f5a"
G1_SOURCE_REANCHOR_COMMIT = "63c710481b4c236e01c2c1327b6ca6b7a610e5c0"
FREEZE_SOURCE_REANCHOR_COMMIT = "39a1930f383f1e3d91c65938e805c9cf1279b30e"


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _line_at(path: Path, lineno: int) -> str:
    lines = _lines(path)
    assert 1 <= lineno <= len(lines), f"{path} has only {len(lines)} lines"
    return lines[lineno - 1]


def _line_has(path: Path, lineno: int, needle: str) -> None:
    content = _line_at(path, lineno)
    assert needle in content, (
        f"{path.name}:{lineno} expected to contain {needle!r}, got: {content!r}"
    )


def _file_has(path: Path, needle: str) -> None:
    assert needle in path.read_text(encoding="utf-8"), (
        f"{path} expected to contain {needle!r}"
    )


def _live_lines(path: Path) -> list[str]:
    """Non-empty, non-comment source lines (comment awareness matters because
    the doc comments in scenario.rs legitimately mention dormant APIs)."""
    return [
        line
        for line in _lines(path)
        if line.strip() and not line.strip().startswith("//")
    ]


def _live_line_has(path: Path, needle: str) -> None:
    """Position-free declaration proof (semantic re-anchor after ADO build 46
    import drift): the needle must occur in a live (non-empty, non-comment)
    source line. Import additions in the file header cannot break this
    contract, and a commented-out mention cannot satisfy it."""
    assert any(needle in line for line in _live_lines(path)), (
        f"{path.name} expected to contain {needle!r} in a live source line"
    )


class TestReportContract:
    def test_report_exists_and_revision_bound(self):
        assert REPORT.is_file(), f"missing report: {REPORT}"
        text = REPORT.read_text(encoding="utf-8")
        assert "PKG159-MOVY-INVENTORY" in text
        assert HEAD_COMMIT in text
        assert G1_SOURCE_REANCHOR_COMMIT in text
        assert FREEZE_SOURCE_REANCHOR_COMMIT in text
        assert "E2=0" in text and "E3=0" in text
        assert "full_loop_accepted=false" in text
        assert "0.0.4" in text
        assert "BitsLabSec/movy" in text

    def test_report_lists_all_ten_subcommands(self):
        text = REPORT.read_text(encoding="utf-8")
        for cmd in (
            "sui trace-tx",
            "sui fuzz",
            "sui fuzz-one",
            "sui test",
            "sui build-deploy",
            "sui replay-seed",
            "sui static-analysis",
            "analysis type-graph",
            "analysis call-graph",
            "analysis export-repo-info",
        ):
            assert f"movy {cmd}" in text, f"report must list 'movy {cmd}'"

    def test_report_attributions_and_gaps(self):
        text = REPORT.read_text(encoding="utf-8")
        for commit in (
            "9d21b546",
            "549c99e0",
            "ef552fbd",
            "5cd9c7d9",
            "4dae50a0",
            "c08b4569",
            "761310a5",
            "0e3ee52f",
            "c1737c48",
            "05c3a014",
        ):
            assert commit in text, f"report must attribute commit {commit}"
        for gap in (
            "CheatScenario",
            "later_ms",
            "take_shared",
            "--version",
            "ipc_framework_observations",
            "2591bf1d",
        ):
            assert gap in text, f"report must cover gap marker {gap!r}"
        assert "koordinatorberichtete" in text.lower() or "Koordinator" in text

    def test_report_documents_p0_state_per_function(self):
        """PKG-159-P0: die Inventur weist jede Cheat-Funktion einzeln aus:
        nativ implementiert + Registrierungsstand, bewusst nicht vorhanden
        mit echtem API-Blocker, oder nur Move-Teststdlib."""
        text = REPORT.read_text(encoding="utf-8")
        assert "PKG-159-P0" in text
        for marker in (
            "next_tx",
            "later_epoch",
            "later_ms",
            "take_shared",
            "CheatScenario",
        ):
            assert marker in text
        # Die drei Statusklassen müssen benannt sein.
        assert "nativ implementiert" in text
        assert "API-Blocker" in text or "nicht vorhanden" in text
        assert "test_scenario.move" in text
        # Echte Cargo-Ergebnisse statt Behauptung.
        assert "cargo test -p movy-sui" in text
        assert "cargo test -p movy" in text or "-p movy " in text
        assert "cargo check --workspace --locked" in text


class TestCliSubcommands:
    def test_sui_subcommand_enum_anchored(self):
        mod = CRATES / "movy" / "src" / "sui" / "mod.rs"
        _line_has(mod, 22, "pub enum SuiSubcommand")
        _line_has(mod, 34, "pub struct SuiArgs")
        text = mod.read_text(encoding="utf-8")
        for variant in (
            "TraceTx(SuiTraceArgs)",
            "Fuzz(SuiFuzzArgs)",
            "FuzzOne(SuiFuzzOneArgs)",
            "Test(SuiTestArgs)",
            "BuildDeploy(SuiBuildDeployArgs)",
            "ReplaySeed(SuiReplaySeedArgs)",
            "StaticAnalysis(SuiStaticAnalysisArgs)",
        ):
            assert variant in text, f"SuiSubcommand must declare {variant}"

    def test_analysis_subcommand_enum_anchored(self):
        mod = CRATES / "movy" / "src" / "analysis" / "mod.rs"
        _line_has(mod, 89, "pub enum AnalysisSubcommand")
        _line_has(mod, 106, "pub struct AnlaysisArgs")
        text = mod.read_text(encoding="utf-8")
        for variant in ("TypeGraph(", "CallGraph(", "ExportRepoInfo("):
            assert variant in text

    def test_aptos_subcommand_commented_out(self):
        main = CRATES / "movy" / "src" / "main.rs"
        text = main.read_text(encoding="utf-8")
        assert "// Aptos(AptosArgs)" in text

    def test_version_flag_now_declared_after_p0(self):
        """PKG-159-P0: `movy --version` wird über #[command(version)]
        unterstützt (vorher Exit 2)."""
        _live_line_has(MOVY_MAIN, '#[command(name = "movy", version)]')
        _file_has(MOVY_MAIN, "fn version_flag_reports_crate_version_via_display_version")
        _file_has(MOVY_MAIN, "fn existing_cli_surface_is_unchanged")

    def test_workspace_manifest(self):
        toml = (MOVY_ROOT / "Cargo.toml").read_text(encoding="utf-8")
        assert 'version = "0.0.4"' in toml
        assert 'members = ["crates/*"]' in toml
        assert "BitsLabSec/movy" in toml


class TestCheatScenarioP0State:
    """Aktiver P0-Vertrag: fünf echte Natives + reine Kerne in scenario.rs,
    ABI-kompatibel zur (weiterhin dormanten) make_backend_cheat!-Registrierung."""

    def test_native_functions_anchored(self):
        _line_has(SCENARIO, 184, "pub fn share_object_impl(")
        _line_has(SCENARIO, 221, "pub fn end_transaction(")
        _line_has(SCENARIO, 231, "pub fn most_recent_id_shared(")
        _line_has(SCENARIO, 249, "pub fn was_taken_shared(")
        _line_has(SCENARIO, 270, "pub fn take_by_id(")

    def test_all_natives_take_cheat_backend_first(self):
        """Signaturvertrag zur make_backend_cheat!-Registrierung in cheats/mod.rs:
        jede Native nimmt &CheatBackend als erstes Argument."""
        for anchor in (184, 221, 231, 249, 270):
            line = _line_at(SCENARIO, anchor + 1)
            assert "_backend: &CheatBackend" in line or "backend: &CheatBackend" in line, (
                f"native at line {anchor} must take &CheatBackend first, got: {line!r}"
            )

    def test_pure_cores_and_error_taxonomy_anchored(self):
        _line_has(SCENARIO, 89, "pub enum TakeError")
        _line_has(SCENARIO, 108, "pub fn latest_object_from_snapshot<'a>(")
        _line_has(SCENARIO, 130, "pub fn most_recent_shared_id_from_snapshot(")
        _line_has(SCENARIO, 154, "pub fn shared_object_contents_from_snapshot(")
        for const_line, name in ((76, "E_CANT_RETURN_OBJECT"), (79, "E_EMPTY_INVENTORY"), (82, "E_OBJECT_NOT_FOUND"), (85, "E_SHARED_NON_NEW_OBJECT")):
            _line_has(SCENARIO, const_line, f"pub const {name}")

    def test_take_shared_building_blocks_real(self):
        """take_shared ist ein Move-Wrapper (cheats.move, dormant) über
        most_recent_id_shared + take_by_id — beide Rust-Bausteine sind jetzt
        nativ implementiert."""
        text = SCENARIO.read_text(encoding="utf-8")
        assert "test_scenario::end_transaction(context, ty_args, args)" in text
        assert "Value::simple_deserialize(&contents, &layout)" in text
        assert "obj_runtime.transfer(" in text
        assert "get_extension_mut!(context)" in text

    def test_native_contract_tests_exist_and_anchored(self):
        assert SCENARIO_TESTS.is_file(), f"missing contract tests: {SCENARIO_TESTS}"
        _line_has(SCENARIO_TESTS, 112, "fn native_abi_matches_the_dormant_registration_contract()")
        _line_has(SCENARIO_TESTS, 123, "fn most_recent_prefers_newest_untaken_shared_object()")
        _line_has(SCENARIO_TESTS, 154, "fn most_recent_skips_non_shared_and_unknown_types()")
        _line_has(SCENARIO_TESTS, 180, "fn take_enforces_shared_type_and_taken_contract()")
        _line_has(SCENARIO_TESTS, 233, "fn latest_version_wins_over_tombstones_and_older_versions()")
        _line_has(SCENARIO_TESTS, 262, "fn simple_deserialize_materializes_bytes_exactly_like_take_by_id_will()")
        _line_has(SCENARIO_TESTS, 275, "fn cheat_backend_thread_safe_wrapper_still_works_with_real_natives()")

    def test_registration_remains_dormant(self):
        """Ehrlicher Negativvertrag: die Natives kompilieren und sind getestet,
        aber es gibt KEINE aktive Registrierung (kein aktiver Caller)."""
        mod = CRATES / "movy-sui" / "src" / "cheats" / "mod.rs"
        live = _live_lines(mod)
        assert not any("all_cheates" in line for line in live), (
            "cheats/mod.rs must not register all_cheates yet (scope: mod.rs untouched)"
        )
        assert not any(line.strip().startswith("macro_rules!") for line in live), (
            "make_cheat!/make_backend_cheat! macros must stay commented"
        )
        exec_rs = CRATES / "movy-replay" / "src" / "exec.rs"
        # Trailing comments (code // comment) must not count as active code.
        exec_live_code = [
            line.split("//")[0]
            for line in _lines(exec_rs)
            if line.strip() and not line.strip().startswith("//")
        ]
        assert not any(".chain(cheats" in code for code in exec_live_code), (
            "exec.rs must not chain cheats natives into all_natives yet"
        )
        # Der aktive Einstieg bleibt new_with_cheats_storage (offener Hook).
        _file_has(exec_rs, "pub fn new_with_cheats_storage")

    def test_ctx_rs_remains_dormant(self):
        ctx = CRATES / "movy-sui" / "src" / "cheats" / "ctx.rs"
        for idx, line in enumerate(_lines(ctx), start=1):
            if line.strip():
                assert line.strip().startswith("//"), (
                    f"ctx.rs:{idx} must stay a comment until PKG-scope extension"
                )

    def test_move_cheats_module_remains_dormant(self):
        cheats_move = CRATES / "movy-sui-stds" / "movy" / "sources" / "cheats.move"
        _line_has(cheats_move, 41, "// public struct CheatScenario {")
        _line_has(cheats_move, 76, "// public fun next_tx(")

    def test_live_cheat_exports_still_exported(self):
        mod = CRATES / "movy-sui" / "src" / "cheats" / "mod.rs"
        _line_has(mod, 48, "pub fn cheat_address()")
        backend = CRATES / "movy-sui" / "src" / "cheats" / "backend.rs"
        _line_has(backend, 45, "pub struct CheatBackend")

    def test_later_ms_still_has_no_rust_declaration(self):
        """later_ms existiert in keiner Upstream-API (echter API-Blocker):
        auch nach P0 darf es keine Rust-Funktionsdeklaration geben — nur die
        ehrliche Doku-Erwähnung des Blockers ist erlaubt."""
        cheats_dir = CRATES / "movy-sui" / "src" / "cheats"
        for rs in cheats_dir.rglob("*.rs"):
            for line in _live_lines(rs):
                assert "fn later_ms" not in line, (
                    f"later_ms must not be declared in {rs} (no upstream API)"
                )
        # Der Delta-t-Semantik-Name existiert nur als Delta-ms-Parameter von
        # later_epoch — in cheats.move (dormant) und sui test_scenario (live).
        cheats_move = CRATES / "movy-sui-stds" / "movy" / "sources" / "cheats.move"
        _file_has(cheats_move, "later_epoch")
        test_scenario = (
            CRATES
            / "movy-sui-stds"
            / "sui-framework"
            / "packages"
            / "sui-framework"
            / "sources"
            / "test"
            / "test_scenario.move"
        )
        _line_has(test_scenario, 340, "public fun later_epoch(")

    def test_next_tx_later_epoch_are_move_level_not_rust_natives(self):
        """next_tx/later_epoch sind Move-Logik (TxContext-Mutation + end_transaction
        als Native), keine eigenen Rust-Natives: in scenario.rs existiert keine
        gleichnamige Native; live sind sie nur in der sui-Framework-Teststdlib."""
        scenario_live = _live_lines(SCENARIO)
        for name in ("fn next_tx", "fn later_epoch", "fn next_epoch", "fn skip_to_epoch"):
            assert not any(name in line for line in scenario_live), (
                f"{name} must not be a Rust native (Move-level wrapper)"
            )
        test_scenario = (
            CRATES
            / "movy-sui-stds"
            / "sui-framework"
            / "packages"
            / "sui-framework"
            / "sources"
            / "test"
            / "test_scenario.move"
        )
        _line_has(test_scenario, 264, "public fun next_tx(")


class TestExtraSourcesChain:
    def test_build_isolation_args_anchored(self):
        env = CRATES / "movy" / "src" / "sui" / "env.rs"
        _line_has(env, 79, "pub struct BuildIsolationArgs")
        _line_has(env, 90, "pub extra_sources: Option<Vec<PathBuf>>")
        _line_has(env, 97, "pub fn with_extra_sources")
        _line_has(env, 129, "pub fn without_extra_sources")

    def test_compile_side_isolation(self):
        compile_rs = CRATES / "movy-sui" / "src" / "compile.rs"
        _line_has(compile_rs, 48, "pub extra_sources: Vec<PathBuf>")
        _line_has(compile_rs, 67, "cfg.extra_source_files = isolation.extra_sources.clone();")

    def test_fork_test_proves_injection(self):
        iso_test = CRATES / "movy-fork-tests" / "tests" / "build_isolation.rs"
        _file_has(iso_test, "fn extra_sources_inject_into_root_test_build")
        _file_has(iso_test, "control: without extra_sources the same package must fail")

    def test_standalone_stager_anchored(self):
        env = CRATES / "movy" / "src" / "sui" / "env.rs"
        _line_has(env, 1654, "fn stage_standalone_extra_sources_package")

    def test_target_args_anchored(self):
        env = CRATES / "movy" / "src" / "sui" / "env.rs"
        _line_has(env, 37, "pub struct SuiTargetArgs")
        _line_has(env, 1413, "pub struct FuzzTargetArgs")

    def test_caller_passes_extra_sources_flag(self):
        bridge = REPO_ROOT / "rust_controller" / "src" / "vm_execution_bridge.rs"
        _file_has(bridge, "resolve_extra_oracle_sources_for_target")
        _file_has(bridge, 'args.push("--extra-sources".to_string());')


class TestMovyControlContract:
    def test_collector_and_applier_anchors(self):
        executor = CRATES / "movy-fuzz" / "src" / "executor.rs"
        _line_has(executor, 375, "fn collect_kuzu_hint_selectors")
        _line_has(executor, 437, "fn collect_ptb_command_selectors")
        _line_has(executor, 453, "fn collect_auto_combo_selectors")
        _line_has(executor, 482, "pub fn apply_cognition_control_json")
        _line_has(executor, 864, "fn maybe_reload_cognition_control")
        _line_has(executor, 824, "fn resolve_worker_output_and_target")

    def test_signal_group_registration(self):
        executor = CRATES / "movy-fuzz" / "src" / "executor.rs"
        text = executor.read_text(encoding="utf-8")
        assert '("kuzu_hints", collect_kuzu_hint_selectors)' in text
        assert '("ptb_commands", collect_ptb_command_selectors)' in text
        assert '("auto_combos", collect_auto_combo_selectors)' in text

    def test_control_paths_and_reload_cadence(self):
        executor = CRATES / "movy-fuzz" / "src" / "executor.rs"
        text = executor.read_text(encoding="utf-8")
        assert '/dev/shm/shadow_ipc' in text
        assert 'movy_control.json' in text
        assert "executions.is_multiple_of(50)" in text

    def test_cognition_boost_unit_test_exists(self):
        executor = CRATES / "movy-fuzz" / "src" / "executor.rs"
        _file_has(
            executor,
            "fn apply_cognition_control_boosts_kuzu_hints_ptb_commands_and_auto_combos",
        )

    def test_writer_side_anchors(self):
        router = REPO_ROOT / "rust_controller" / "src" / "storage_router" / "mod.rs"
        _file_has(router, "movy_control_<target_name>.json")
        engine = REPO_ROOT / "scripts" / "shadow_movy_l0_l9_engine.py"
        _file_has(engine, "movy_control_{t_name}.json")
        _file_has(engine, "synthesize_move_extra_oracle_module")


class TestTreeTracer:
    def test_tracer_struct_anchors(self):
        tree = CRATES / "movy-replay" / "src" / "tracer" / "tree.rs"
        _line_has(tree, 277, "pub struct TreeTracer")
        _line_has(tree, 282, "pub fn new() -> Self")
        _line_has(tree, 288, "pub fn take_inner")

    def test_trace_tx_uses_treetracer(self):
        trace = CRATES / "movy" / "src" / "sui" / "trace.rs"
        _live_line_has(trace, "pub struct SuiTraceArgs")
        _live_line_has(trace, "pub async fn run")
        _live_line_has(trace, "fn preceding_checkpoint")
        text = trace.read_text(encoding="utf-8")
        assert "TreeTracer::new()" in text
        assert "cannot trace a transaction at genesis checkpoint 0" in text

    def test_snapshot_writer_anchors(self):
        sui_fuzz = CRATES / "movy-fuzz" / "src" / "operations" / "sui_fuzz.rs"
        _line_has(sui_fuzz, 135, "pub fn write_atomic_tree_trace_snapshot")
        _line_has(sui_fuzz, 195, "pub fn persist_verified_crash_multi_vault")
        _line_has(sui_fuzz, 787, "/dev/shm/shadow_ipc/tree_traces")
        _line_has(sui_fuzz, 421, "pub fn oracles")

    def test_three_crash_vaults(self):
        sui_fuzz = CRATES / "movy-fuzz" / "src" / "operations" / "sui_fuzz.rs"
        text = sui_fuzz.read_text(encoding="utf-8")
        assert "verified_crashes_vault.jsonl" in text
        assert "master_live_crashes_vault.jsonl" in text
        assert "live_crashes_stream.jsonl" in text


class TestOracles:
    def test_seven_oracles_registered(self):
        sui_fuzz = CRATES / "movy-fuzz" / "src" / "operations" / "sui_fuzz.rs"
        lines = _lines(sui_fuzz)
        block = "\n".join(lines[420:439])
        for oracle in (
            "BoolJudgementOracle",
            "InfiniteLoopOracle",
            "PrecisionLossOracle",
            "TypeConversionOracle",
            "OverflowOracle",
            "ProceedsOracle",
            "TypedBugOracle",
        ):
            assert oracle in block, f"oracles() block must register {oracle}"


class TestStaticAnalysisInventory:
    def test_detector_modules_present(self):
        detectors_dir = CRATES / "movy-static-analysis" / "src" / "sui"
        expected = {
            "bool_judgement.rs",
            "infinite_loop.rs",
            "precision_loss.rs",
            "type_conversion.rs",
            "unchecked_return.rs",
            "unused_const.rs",
            "unused_private_fun.rs",
            "unused_struct.rs",
            "generate_bytecode.rs",
            "common.rs",
        }
        present = {p.name for p in detectors_dir.glob("*.rs")}
        missing = expected - present
        assert not missing, f"missing detector modules: {sorted(missing)}"

    def test_static_analysis_args_anchored(self):
        sa = CRATES / "movy" / "src" / "sui" / "static_analysis.rs"
        _line_has(sa, 26, "pub struct SuiStaticAnalysisArgs")
        _line_has(sa, 57, "fn collect_static_analysis_grpc_ids")

    def test_export_repo_info_guard(self):
        eri = CRATES / "movy" / "src" / "analysis" / "export_repo_info.rs"
        _line_has(eri, 26, "pub struct ExportRepoInfoArgs")
        _line_has(eri, 81, "fn reject_existing_sqlite_files")


class TestOtherSubcommandAnchors:
    def test_arg_struct_anchors(self):
        cases = [
            (CRATES / "movy" / "src" / "sui" / "fuzz.rs", 410, "pub struct SuiFuzzArgs"),
            (CRATES / "movy" / "src" / "sui" / "fuzz.rs", 483, "pub async fn run"),
            (CRATES / "movy" / "src" / "sui" / "fuzz_one.rs", 17, "pub struct SuiFuzzOneArgs"),
            (CRATES / "movy" / "src" / "sui" / "test.rs", 26, "pub struct SuiTestArgs"),
            (CRATES / "movy" / "src" / "sui" / "deploy.rs", 24, "pub struct SuiBuildDeployArgs"),
            (CRATES / "movy" / "src" / "sui" / "replay.rs", 36, "pub struct SuiReplaySeedArgs"),
            (CRATES / "movy" / "src" / "analysis" / "call_graph.rs", 10, "pub struct CallGraphArgs"),
            (CRATES / "movy" / "src" / "analysis" / "type_graph.rs", 10, "pub struct TypeGraphArgs"),
        ]
        for path, lineno, needle in cases:
            _line_has(path, lineno, needle)

    def test_fuzz_flags_present(self):
        fuzz = CRATES / "movy" / "src" / "sui" / "fuzz.rs"
        text = fuzz.read_text(encoding="utf-8")
        for flag in (
            "pub typed_bug_abort: bool",
            "pub disable_profit_oracle: bool",
            "pub disable_defects_oracle: bool",
            "pub flash_wrapper: Option<String>",
            "pub pyth_vaa_prefix: Option<String>",
            "pub force_removal: bool",
        ):
            assert flag in text, f"SuiFuzzArgs must keep flag {flag}"

    def test_flash_wrapper_from_venue(self):
        flash = CRATES / "movy-fuzz" / "src" / "flash.rs"
        _line_has(flash, 10, "pub struct FlashWrapper")
        _line_has(flash, 25, "pub fn from_venue")


class TestInventoryOnlyStatic:
    def test_report_no_runtime_acceptance_claim(self):
        text = REPORT.read_text(encoding="utf-8")
        # E1-only Inventur: kein E2/E3-Runtime-Akzeptanzanspruch. Cargo-Tests
        # im PKG-159-P0-Container sind nativer Code-Beweis, keine VM-Abnahme.
        assert "E2=0" in text and "E3=0" in text
        assert "full_loop_accepted=false" in text
        assert "nicht eigenständig gemessen" in text or "Koordinator" in text
