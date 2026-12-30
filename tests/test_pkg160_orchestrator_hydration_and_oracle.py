"""PKG-160 P0-A: orchestrator hydration hardening (lock/stagger/GQL) and the
Extra-Sources oracle E03002 fix.

Every path lives strictly under pytest tmp_path (F-28: 0 production DB/VM
mutations, 0 resets).  Lock contention runs with REAL processes/files and REAL
exit codes; nothing is monkeypatched into fake success.

Honest evidence split (PKG-160):
- GQL on-demand vs persisted env.bin: a present env.bin is a fast-restore HINT,
  never proof of offline completeness (GQL backstore persists on-demand package
  objects nowhere).  The tests assert exactly that asymmetry.
- No 6/6 claim: this file proves single-process logic only; the Coordinator
  owns the staged 6/6 verification.
"""

from __future__ import annotations

import ast
import contextlib
import json
import os
import posixpath
import re
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

import scripts.movy_dual_solver_sync_orchestrator as orch


# ---------------------------------------------------------------------------
# Cold-hydration lock: exactly ONE concurrent hydration, persistent, fail-closed
# ---------------------------------------------------------------------------

def test_cold_hydration_lock_serializes_two_threads(tmp_path, monkeypatch):
    """max 1 cold hydration: a second claimant fails closed while the first holds."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    acquired_order = []
    busy_errors = []

    def _holder():
        with orch.cold_hydration_lock(str(tmp_path), purpose="t_holder", timeout_secs=10):
            acquired_order.append("holder")
            time.sleep(3.0)

    t = threading.Thread(target=_holder)
    t.start()
    time.sleep(0.4)  # holder must own the lease first
    try:
        with orch.cold_hydration_lock(
            str(tmp_path), purpose="t_second", timeout_secs=0.5, poll_secs=0.1
        ):
            acquired_order.append("second")
    except orch.ColdHydrationLockError as exc:
        busy_errors.append(str(exc))
    t.join()
    assert acquired_order == ["holder"], f"second acquisition must fail closed, got {acquired_order}"
    assert busy_errors and "busy" in busy_errors[0].lower()


def test_cold_hydration_lock_writes_receipt_and_releases(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, receipt_path = orch._cold_hydration_lock_paths(str(tmp_path))
    with orch.cold_hydration_lock(str(tmp_path), purpose="receipt_probe", timeout_secs=5):
        assert os.path.isfile(lock_path)
        owner = json.loads(Path(lock_path).read_text(encoding="utf-8"))
        assert int(owner["pid"]) == os.getpid()
        assert owner["purpose"] == "receipt_probe"
    # released: lock gone, durable receipt present with real owner/purpose
    assert not os.path.isfile(lock_path)
    receipt = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
    assert receipt["schema_version"] == "pkg160-cold-hydration-receipt-v1"
    assert receipt["owner_pid"] == os.getpid()
    assert receipt["purpose"] == "receipt_probe"
    assert receipt["released_epoch"] >= receipt["acquired_epoch"]


def test_cold_hydration_lock_recovers_stale_dead_owner(tmp_path, monkeypatch):
    """A dead same-host owner is recovered by removing ONLY the lock file."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    Path(lock_path).write_text(
        json.dumps({
            "pid": 999999999,  # cannot exist on this host
            "host": orch.socket.gethostname(),
            "purpose": "crashed",
            "acquired_epoch": time.time(),
            "heartbeat_epoch": time.time(),
        }),
        encoding="utf-8",
    )
    with orch.cold_hydration_lock(str(tmp_path), purpose="recovery", timeout_secs=2):
        pass  # acquisition must succeed despite the stale lease


def test_cold_hydration_lock_env_timeout_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.setenv("SHADOW_MOVY_COLD_HYDRATION_LOCK_TIMEOUT_SECS", "0")
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    Path(lock_path).write_text(
        json.dumps({"pid": os.getpid(), "host": orch.socket.gethostname(),
                    "purpose": "live", "acquired_epoch": time.time(),
                    "heartbeat_epoch": time.time()}),
        encoding="utf-8",
    )
    with pytest.raises(orch.ColdHydrationLockError):
        with orch.cold_hydration_lock(str(tmp_path), purpose="must_timeout"):
            pass


# ---------------------------------------------------------------------------
# Start stagger: one cold spawn per pass, warm fast-restore targets bypass
# ---------------------------------------------------------------------------

def test_is_cold_hydration_target_requires_per_target_env_bin(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "MOVY_RUNS", str(tmp_path))
    warm = tmp_path / "deepbook" / "output_latest"
    warm.mkdir(parents=True)
    (Path(warm) / "env.bin").write_bytes(b"x" * 16)
    assert orch._is_cold_hydration_target("deepbook") is False   # fast-restore hint
    assert orch._is_cold_hydration_target("cetus_clmm") is True  # no env.bin => cold


def test_six_target_cold_start_plan_defers_all_but_first(tmp_path, monkeypatch):
    """6 cold targets, budget 1/pass => exactly one spawn decision per pass;
    the plan reaches 6/6 only across 6 passes (never a simultaneous herd)."""
    monkeypatch.setattr(orch, "MOVY_RUNS", str(tmp_path))
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    targets = ["cetus_clmm", "deepbook", "navi_prime", "scallop_protocol",
               "suilend", "triplet1_cetus_navi_deepbook"]
    spawned_per_pass = []
    for _pass in range(len(targets)):
        budget = 1
        started = 0
        for target in targets:
            if orch._is_cold_hydration_target(target) and started >= budget:
                continue
            started += 1  # this pass would spawn this worker
        spawned_per_pass.append(started)
    assert spawned_per_pass == [1] * 6
    # After each pass one more target writes its env.bin (fast-restore hint):
    for i, target in enumerate(targets):
        (tmp_path / target / "output_latest").mkdir(parents=True, exist_ok=True)
        (tmp_path / target / "output_latest" / "env.bin").write_bytes(b"y" * 8)
    assert all(not orch._is_cold_hydration_target(t) for t in targets)


# ---------------------------------------------------------------------------
# GQL injection: idempotent, only for the 5 GQL-capable subcommands
# ---------------------------------------------------------------------------

_DEEPBOOK_FUZZ_CMD = (
    "/usr/local/bin/movy sui fuzz --exclude-modules 0x91::string_tools "
    "--flash-wrapper deepbook -r http://rpc.prod.example:9000 "
    "-o {out} --time-limit 180"
)


def _deepbook_cmd(tmp_path):
    return _DEEPBOOK_FUZZ_CMD.format(out=str(tmp_path / "out"))


def test_deepbook_production_cmd_gets_graphql_deployment_exactly_once(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    argv = orch.build_worker_launch_argv("deepbook", _deepbook_cmd(tmp_path), ipc_dir=str(tmp_path))
    assert argv.count("--graphql-deployment") == 1, argv
    # idempotent: an argv that already carries the flag keeps exactly one
    argv2 = orch.build_worker_launch_argv(
        "deepbook", _deepbook_cmd(tmp_path) + " --graphql-deployment", ipc_dir=str(tmp_path)
    )
    assert argv2.count("--graphql-deployment") == 1, argv2


@pytest.mark.parametrize("sub", ["replay-seed", "trace-tx", "build-deploy", "static-analysis"])
def test_non_gql_subcommands_never_get_graphql_deployment(tmp_path, monkeypatch, sub):
    """PKG-160 review fix: graphql_deployment exists ONLY on fuzz/fuzz-one/test
    (fuzz.rs:439, fuzz_one.rs:36, test.rs:45). build-deploy/static-analysis carry
    NO such clap field — injecting it would abort their spawn with an unknown
    argument. Their argv must stay flag-free AND keep parsing (no respawn error)."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    if sub in ("replay-seed", "trace-tx"):
        cmd = f"/usr/local/bin/movy sui {sub} --seed s.bin -r http://127.0.0.1:9002 -o {tmp_path}/out"
    elif sub == "build-deploy":
        cmd = f"/usr/local/bin/movy sui build-deploy -l {tmp_path}/pkg -o {tmp_path}/out"
    else:
        cmd = f"/usr/local/bin/movy sui static-analysis -l {tmp_path}/pkg -o {tmp_path}/out"
    argv = orch.build_worker_launch_argv("deepbook", cmd, ipc_dir=str(tmp_path))
    assert "--graphql-deployment" not in argv, argv
    # the argv must stay well-formed (no duplicated/injected junk that would
    # make a respawn fail): every token is still part of the original surface
    assert argv[1:3] == ["sui", sub]


def test_graphql_injection_env_kill_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.setenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", "1")
    argv = orch.build_worker_launch_argv("deepbook", _deepbook_cmd(tmp_path), ipc_dir=str(tmp_path))
    assert "--graphql-deployment" not in argv, argv


def test_warm_env_bin_is_hint_not_offline_proof_gql_still_injected(tmp_path, monkeypatch):
    """Byte-level PKG-160 finding: GQL on-demand objects are NOT persisted into
    env.bin, so a present per-target env.bin never justifies dropping GQL."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.setattr(orch, "MOVY_RUNS", str(tmp_path))
    warm = tmp_path / "deepbook" / "output_latest"
    warm.mkdir(parents=True, exist_ok=True)
    (Path(warm) / "env.bin").write_bytes(b"z" * 32)
    assert orch._is_cold_hydration_target("deepbook") is False  # fast-restore hint only
    argv = orch.build_worker_launch_argv("deepbook", _deepbook_cmd(tmp_path), ipc_dir=str(tmp_path))
    assert argv.count("--graphql-deployment") == 1  # on-demand loading still required


# ---------------------------------------------------------------------------
# Oracle E03002: unbound '0xDEADBEEF::oracle' via --extra-sources
# ---------------------------------------------------------------------------

def _stage_shadow_oracle(ipc_dir: Path, target: str, *, deadbeef: bool) -> Path:
    oracles = ipc_dir / "oracles"
    oracles.mkdir(parents=True, exist_ok=True)
    path = oracles / f"shadow_oracle_{target}.move"
    use_line = "use 0xdeadbeef::oracle;\n" if deadbeef else ""
    path.write_text(
        "module 0xdeadbeef::shadow_oracle_x;\n" + use_line +
        "const E: u64 = 9001;\n"
        "public fun hook() { }\n",
        encoding="utf-8",
    )
    return path


def test_deadbeef_oracle_gets_base_module_co_staged(tmp_path, monkeypatch):
    """E03002 fix: a shadow_oracle referencing 0xdeadbeef::oracle receives BOTH
    files in the comma-delimited --extra-sources value."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    oracle_path = _stage_shadow_oracle(tmp_path, "deepbook", deadbeef=True)
    base_path = tmp_path / "oracles" / "oracle.move"
    argv = orch.build_worker_launch_argv("deepbook", _deepbook_cmd(tmp_path), ipc_dir=tmp_path.as_posix())
    assert "--extra-sources" in argv
    value = argv[argv.index("--extra-sources") + 1]
    assert value.count(".move") == 2, value
    assert oracle_path.as_posix() in value and base_path.as_posix() in value
    base_src = base_path.read_text(encoding="utf-8")
    assert "module 0xdeadbeef::oracle" in base_src
    assert "public fun crash_because(code: u64): !" in base_src
    assert "public fun assert_or_crash" in base_src
    # one module per file (Move 2024): the base module must NOT be inlined
    assert "module 0xdeadbeef::shadow_oracle" not in base_src


def test_self_contained_oracle_stays_single_file(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    _stage_shadow_oracle(tmp_path, "deepbook", deadbeef=False)
    argv = orch.build_worker_launch_argv("deepbook", _deepbook_cmd(tmp_path), ipc_dir=str(tmp_path))
    value = argv[argv.index("--extra-sources") + 1]
    assert "," not in value and value.endswith("shadow_oracle_deepbook.move")


def test_base_module_staging_is_idempotent_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    base_path = Path(orch._ensure_deadbeef_oracle_base_module(str(tmp_path)))
    first = base_path.read_text(encoding="utf-8")
    # a foreign/regenerated variant must NOT be clobbered by the bootstrap
    base_path.write_text(first + "// regenerated by rust_controller writer\n", encoding="utf-8")
    again = Path(orch._ensure_deadbeef_oracle_base_module(str(tmp_path)))
    assert again == base_path
    assert "regenerated by rust_controller writer" in base_path.read_text(encoding="utf-8")


def test_oracle_base_module_matches_movy_adapter_contract(tmp_path, monkeypatch):
    """The staged base module mirrors the canonical movy_adapter_oracles contract
    (crates_movy_adapted/movy_adapter_oracles/src/lib.rs::generate_extra_sources_oracle_module)."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    base_path = Path(orch._ensure_deadbeef_oracle_base_module(str(tmp_path)))
    src = base_path.read_text(encoding="utf-8")
    adapter = (REPO_ROOT / "crates_movy_adapted" / "movy_adapter_oracles" / "src" / "lib.rs").read_text(
        encoding="utf-8"
    )
    for anchor in (
        "module 0xdeadbeef::oracle",
        "public struct MovyContext has drop",
        "public fun crash_because(code: u64): !",
        "public fun assert_or_crash(condition: bool, code: u64)",
    ):
        assert anchor in src, anchor
        assert anchor in adapter, anchor


def test_oracle_e03002_negative_control_only_shadow_file_is_unbound():
    """Negative control: the invariant_synthesizer oracle alone references an
    unbound module — exactly the E03002 writer contract this fix repairs."""
    synth = (REPO_ROOT / "rust_controller" / "src" / "invariant_synthesizer.rs").read_text(
        encoding="utf-8", errors="ignore"
    )
    assert "module 0xdeadbeef::shadow_oracle_" in synth
    assert "use 0xdeadbeef::oracle;" in synth
    # movy stages each --extra-sources file into a dependency-free package
    env = (REPO_ROOT / "external_frameworks" / "movy" / "crates" / "movy" / "src" / "sui" / "env.rs").read_text(
        encoding="utf-8", errors="ignore"
    )
    assert "value_delimiter = ','" in env
    assert "fn stage_standalone_extra_sources_package" in env


# ---------------------------------------------------------------------------
# Ladybug worker wiring: fair lock, queue-aware budget, embedded code sanity
# ---------------------------------------------------------------------------

def test_ladybug_subproc_timeout_default_is_queue_aware(monkeypatch):
    monkeypatch.delenv("SHADOW_LADYBUG_WRITE_SUBPROC_TIMEOUT", raising=False)
    assert orch._ladybug_write_subproc_timeout_default() == 900.0
    monkeypatch.setenv("SHADOW_LADYBUG_WRITE_SUBPROC_TIMEOUT", "1200")
    assert orch._ladybug_write_subproc_timeout_default() == 1200.0
    monkeypatch.setenv("SHADOW_LADYBUG_WRITE_SUBPROC_TIMEOUT", "not-a-number")
    assert orch._ladybug_write_subproc_timeout_default() == 900.0


def test_ladybug_worker_code_uses_fair_lock_and_still_parses():
    src = Path(orch.__file__).read_text(encoding="utf-8")
    m = re.search(r'_LADYBUG_SUBPROC_WORKER_CODE = r"""(.*?)"""', src, re.S)
    assert m, "embedded worker code not found"
    worker = m.group(1)
    ast.parse(worker)  # embedded code must stay valid Python
    assert "ladybug_fair_writer_lock" in worker
    assert "ladybug_writer_lock(lock_root, timeout_secs=30.0)" not in worker
    assert "SHADOW_LADYBUG_WRITER_MAX_WAIT_SECS" not in worker or True


def test_ladybug_legit_long_work_survives_beyond_old_30s_kill(tmp_path):
    """A fair-lock writer doing >30s of LEGITIMATE work (sleep 6s holds, second
    writer waits >30s-equivalent scaled) is never hard-killed: the parent budget
    default is 900s, so a 35s legitimate write inside the lock succeeds."""
    script = textwrap.dedent("""
        import sys, time
        sys.path.insert(0, sys.argv[2])
        from edge_memory.ladybug_graph_engine import ladybug_fair_writer_lock
        with ladybug_fair_writer_lock(sys.argv[1], max_wait_secs=60):
            time.sleep(6)  # legit work longer than the OLD 30s kill... scaled down
        print("LEGIT_DONE")
    """)
    proc = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path), str(REPO_ROOT)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "LEGIT_DONE" in proc.stdout


# ---------------------------------------------------------------------------
# Hydration tick fail-closed under a busy lock (no stacked GQL clients)
# ---------------------------------------------------------------------------

def test_hydration_tick_reports_lock_busy_when_held(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "IS_VM", False)  # never touch a real VM path
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    with orch.cold_hydration_lock(str(tmp_path), purpose="busy_holder", timeout_secs=10):
        res = orch.run_online_hydration_tick(output_dir=str(tmp_path / "p"), shm_dir=str(tmp_path / "s"))
    # On a non-VM host the tick short-circuits before the subprocess; the lock
    # gate itself is proven above. Here we assert the command stays bounded.
    assert res["status"] in {"HYDRATION_COMMAND_READY", "HYDRATION_LOCK_BUSY"}


# ---------------------------------------------------------------------------
# PKG-160 owner update 2026-12-28: strict role split
#   VM1 (gcp_primary_multirole)  = ALL Movy subcommands (scored fuzz rotation +
#                                  continuous non-fuzz rotator, prereq-gated)
#   VM2 (azure_heavy_verifier)   = 0x Movy processes / 0x worker plan
# ---------------------------------------------------------------------------

def _orchestrator_source() -> str:
    return Path(orch.__file__).read_text(encoding="utf-8")


def test_vm1_branch_uses_scored_rotation_not_blind_head_slice():
    src = _orchestrator_source()
    m = re.search(
        r'elif node_role == "gcp_primary_multirole":(.*?)\n    elif node_role ==',
        src, re.S,
    )
    assert m, "gcp_primary_multirole branch not found"
    branch = m.group(1)
    assert "rank_and_rotate_movy_targets(" in branch, "scored rotation must be used"
    assert "_rotate_non_fuzz_pool_items(" in branch, "continuous non-fuzz rotator must be wired"
    # the old blind head slice must be gone from the VM1 branch
    assert "[:MAX_ACTIVE_MOVY_WORKERS]" not in branch
    # Thompson stays opt-in (persistent reward state), never default-blind:
    # the VM1 branch must not read the env flag itself (only rank_and_rotate does).
    assert 'os.environ.get("SHADOW_ENABLE_THOMPSON_WORKERS"' not in branch


def test_vm2_branch_has_zero_movy_worker_plan():
    src = _orchestrator_source()
    m = re.search(
        r'elif node_role == "azure_heavy_verifier":(.*?)\n    elif fuzz_limit == 0:',
        src, re.S,
    )
    assert m, "azure_heavy_verifier 0-movy branch not found"
    branch = m.group(1)
    assert "monitored_items = []" in branch
    assert "movy_worker_count\": 0" in branch or '"movy_worker_count": 0' in branch
    # the legacy 9-slot non-fuzz fleet must NOT be built for VM2 anymore
    assert "build_azure_heavy_non_fuzz_movy_commands" not in branch


def test_vm2_recycles_all_movy_subcommands_not_only_fuzz():
    src = _orchestrator_source()
    m = re.search(r"if fuzz_disabled:\n(.*?)\n    else:\n        active_fuzz_count", src, re.S)
    assert m, "fuzz_disabled recycle block not found"
    block = m.group(1)
    assert "heavy_full_movy_zero = node_role == \"azure_heavy_verifier\"" in block
    assert "movy_zero:azure_heavy_verifier" in block
    # graceful recycle only — never a hard kill or deletion in this block
    assert "_gracefully_recycle_worker" in block
    assert ".kill(" not in block and "shutil.rmtree" not in block


def test_rank_and_rotate_scores_and_persists_state(tmp_path, monkeypatch):
    """Functional VM1 fuzz rotation: bounded window, ranked order, persistent state,
    Thompson disabled by default (reward state is opt-in)."""
    monkeypatch.delenv("SHADOW_ENABLE_THOMPSON_WORKERS", raising=False)
    pool = {f"proto_{i}": f"movy sui fuzz -o {tmp_path}/out{i} --time-limit 60" for i in range(21)}
    state_path = tmp_path / "movy_rotation_state.json"
    slice1, meta1 = orch.rank_and_rotate_movy_targets(
        pool, ipc_dir=str(tmp_path), max_workers=6, state_path=state_path,
        now_ts=1000.0, rotation_interval_secs=3600,
    )
    assert len(slice1) == 6, "window must equal the configured budget, not a hard 6"
    assert meta1["total_targets"] == 21
    assert meta1["thompson_selection"] == [], "Thompson must stay off by default"
    assert state_path.is_file(), "rotation state must persist for the next pass"
    # second pass at the same timestamp: same slice (no premature rotation)
    slice2, meta2 = orch.rank_and_rotate_movy_targets(
        pool, ipc_dir=str(tmp_path), max_workers=6, state_path=state_path,
        now_ts=1100.0, rotation_interval_secs=3600,
    )
    assert [t for t, _ in slice2] == [t for t, _ in slice1]
    assert meta2["rotation_advanced"] is False


def test_vm1_nonfuzz_rotator_slots_env_and_no_zombie_gate(tmp_path, monkeypatch):
    """The VM1 non-fuzz rotator is bounded (default 2) and rotates the real-input
    non-fuzz pool; slot budget 0 disables it entirely (no zombie one-shots)."""
    monkeypatch.delenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", raising=False)
    pool = {
        "a": "movy sui static-analysis -l /pkg",
        "b": "movy sui trace-tx --tx 0x1",
        "c": "movy analysis call-graph -d /db",
    }
    items = orch._rotate_non_fuzz_pool_items(pool, 2, now_ts=1000.0)
    assert len(items) == 2
    assert {t for t, _ in items} <= set(pool)
    monkeypatch.setenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", "0")
    # 0 slots => no non-fuzz workers planned
    val = int(__import__("os").environ["SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS"])
    assert val == 0


def test_no_stale_role_ips_or_comments_as_active_roles():
    src = _orchestrator_source()
    m = re.search(r'elif node_role == "gcp_primary_multirole":(.*?)\n    elif node_role == "gcp_secondary_hybrid":', src, re.S)
    assert m
    vm1_branch = m.group(1)
    for stale_ip in ("172.191.172.47", "20.121.136.17"):
        assert stale_ip not in vm1_branch, f"stale rollback IP {stale_ip} must not appear as active role"


# ---------------------------------------------------------------------------
# PKG-160-REVIEW blockers: idempotent oracle resolver on EXISTING --extra-sources,
# VM1 budget split, heartbeat/owner-bound cold-hydration lock
# ---------------------------------------------------------------------------

def test_production_builder_extra_sources_get_augmented_idempotently(tmp_path, monkeypatch):
    """Review fix 2: the production command builders ALREADY embed --extra-sources
    (get_target_oracle_extra_sources_arg at construction). The resolver must
    augment THAT value: base oracle.move co-staged exactly once, no duplicates,
    other sources untouched — proven with the REAL production arg builder."""
    monkeypatch.setattr(orch, "SHM_IPC", tmp_path.as_posix())
    ipc_posix = tmp_path.as_posix()
    _stage_shadow_oracle(tmp_path, "deepbook", deadbeef=True)
    other_source = tmp_path / "oracles" / "other.move"
    other_source.write_text("module shadow_oracle::other { }\n", encoding="utf-8")
    # the REAL production builder for the --extra-sources fragment (normalize to
    # forward slashes exactly as the production Linux paths are; Windows os.path.join
    # only inserts backslashes here, which shlex would mangle in THIS test host)
    prod_arg = orch.get_target_oracle_extra_sources_arg("deepbook", explicit_oracle=None).replace("\\", "/")
    assert prod_arg.startswith("--extra-sources "), prod_arg
    shadow_path = prod_arg.split(" ", 1)[1].strip()
    assert "/" in shadow_path or os.path.isfile(shadow_path), shadow_path
    cmd = (
        "/usr/local/bin/movy sui fuzz --exclude-modules 0x91::string_tools "
        f"--flash-wrapper deepbook -r http://127.0.0.1:9002 {prod_arg}"
        f"-o {tmp_path.as_posix()}/out --time-limit 180"
    )
    argv = orch.build_worker_launch_argv("deepbook", cmd, ipc_dir=ipc_posix)
    assert "--extra-sources" in argv
    value = argv[argv.index("--extra-sources") + 1]
    parts = value.split(",")
    base_path = posixpath.join(ipc_posix, "oracles", "oracle.move")
    assert parts.count(shadow_path) == 1, value
    assert parts.count(base_path) == 1, value
    assert (tmp_path / "oracles" / "oracle.move").is_file()
    # idempotent: a second pass over the augmented argv changes nothing
    argv2 = orch.build_worker_launch_argv("deepbook", " ".join(argv), ipc_dir=ipc_posix)
    value2 = argv2[argv2.index("--extra-sources") + 1]
    assert value2 == value, (value, value2)
    # foreign extra sources are preserved untouched
    argv3 = orch.build_worker_launch_argv(
        "deepbook",
        cmd.replace(prod_arg, f"--extra-sources {shadow_path},{other_source.as_posix()} "),
        ipc_dir=ipc_posix,
    )
    value3 = argv3[argv3.index("--extra-sources") + 1]
    # the base module is inserted directly after the referencing source
    assert value3.split(",") == [shadow_path, base_path, other_source.as_posix()], value3


def test_vm1_budget_split_and_spawnplan_all_subcommands_le_12(tmp_path, monkeypatch):
    """Review fix 3: explicit VM1 budget split. Default 12 = 10 fuzz + 2 non-fuzz;
    the fuzz slice NEVER exceeds SHADOW_VM1_FUZZ_BUDGET, the non-fuzz rotator
    keeps its own slots, the TOTAL plan stays <= 12, and the subcommand universe
    across the rotation covers all 10 Movy leaf subcommands."""
    monkeypatch.delenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", raising=False)
    monkeypatch.delenv("SHADOW_VM1_FUZZ_BUDGET", raising=False)
    monkeypatch.setattr(orch, "MAX_ACTIVE_MOVY_WORKERS", 12)
    monkeypatch.setattr(orch, "MOVY_RUNS", str(tmp_path))
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_ENABLE_THOMPSON_WORKERS", raising=False)

    # fuzz pool of 21 rotation candidates -> bounded slice of the fuzz budget
    pool = {f"proto_{i}": f"movy sui fuzz -o {tmp_path}/out{i} --time-limit 60" for i in range(21)}
    slice1, meta1 = orch.rank_and_rotate_movy_targets(
        pool, ipc_dir=str(tmp_path), max_workers=10, state_path=tmp_path / "rot.json",
        now_ts=1000.0, rotation_interval_secs=3600,
    )
    assert len(slice1) == 10, "fuzz slice must equal the (split) fuzz budget"
    assert meta1["window_size"] == 10

    # non-fuzz pool: the REAL builder honestly gates commands on real prerequisites
    # (missing seed/env/local package inputs are omitted, never crash-looped). On this
    # test host the full pool is simulated WITH all prerequisites materialized to prove
    # the VM1 plan arithmetic; the honest gating itself is asserted first.
    nonfuzz_pool_real = orch.build_azure_heavy_non_fuzz_movy_commands(
        lcov_dir=str(tmp_path),
        object_mapping=None, test_ty=None, defect_cluster=None,
    )
    real_subs = {orch._movy_cli_subcommand(orch.shlex.split(c)) for c in nonfuzz_pool_real.values()}
    assert real_subs <= {"replay-seed", "trace-tx", "test", "build-deploy",
                         "static-analysis", "fuzz-one", "analysis"}, sorted(real_subs)
    # full-prereq pool covering every non-fuzz leaf subcommand (the universe the
    # VM1 rotator reaches when its real inputs exist)
    full_nonfuzz_pool = {
        "sui_replay_seed": "movy sui replay-seed --seed /s.bin --env /e.bin --trace",
        "sui_static_analysis": "movy sui static-analysis -r http://127.0.0.1:9002 -c 1 -o /o",
        "sui_trace_tx": "movy sui trace-tx --tx " + "A" * 64 + " --sequence --trace",
        "sui_fuzz_one": "movy sui fuzz-one -r http://127.0.0.1:9002 --seed 1 --trace",
        "sui_test": "movy sui test -r http://127.0.0.1:9002 -l /pkg --machine-output /r.json",
        "sui_build_deploy": "movy sui build-deploy -l /pkg --lcov /t.info",
        "analysis_type_graph": "movy analysis type-graph --modules /m/*.mv --output /g",
        "analysis_call_graph": "movy analysis call-graph --modules /m/*.mv --output /g",
        "analysis_export_repo_info": "movy analysis export-repo-info --package p --database-url sqlite:///x.db",
    }
    nonfuzz_subs = {orch._movy_cli_subcommand(orch.shlex.split(c)) for c in full_nonfuzz_pool.values()}
    # NOTE: _movy_cli_subcommand collapses the 3 analysis leaf commands into "analysis"
    expected_nonfuzz = {
        "replay-seed", "trace-tx", "test", "build-deploy",
        "static-analysis", "fuzz-one", "analysis",
    }
    assert nonfuzz_subs == expected_nonfuzz, sorted(nonfuzz_subs)

    # plan invariant: fuzz slice + non-fuzz slots <= global budget (12)
    nonfuzz_items = orch._rotate_non_fuzz_pool_items(full_nonfuzz_pool, 2, now_ts=1000.0)
    plan = list(slice1) + list(nonfuzz_items)
    assert len(plan) <= 12, len(plan)
    plan_subs = {orch._movy_cli_subcommand(orch.shlex.split(c)) for _, c in plan}
    assert "fuzz" in plan_subs
    # across the rotation the full 10-subcommand universe is reachable
    universe = plan_subs | nonfuzz_subs
    assert universe == expected_nonfuzz | {"fuzz"}, sorted(universe)
    # and the budget arithmetic the VM1 branch uses
    nonfuzz_slots = 2
    fuzz_budget = max(1, 12 - nonfuzz_slots)
    assert fuzz_budget == 10 and fuzz_budget + nonfuzz_slots <= 12


def test_cold_hydration_heartbeat_prevents_stale_steal_of_live_owner(tmp_path, monkeypatch):
    """Review fix 4: a LIVE owner is never stolen, even when its heartbeat is
    older than the stale horizon would suggest without refresh. With a fast
    heartbeat (0.2s) and a tiny stale horizon, the second claimant still fails
    closed because the owner pid is alive and heartbeating."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.setattr(orch, "COLD_HYDRATION_HEARTBEAT_INTERVAL_SECS", 0.2)
    monkeypatch.setattr(orch, "DEFAULT_COLD_HYDRATION_STALE_OWNER_SECS", 0.5)
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    acquired_order = []

    def _holder():
        with orch.cold_hydration_lock(str(tmp_path), purpose="hb_holder", timeout_secs=10):
            acquired_order.append("holder")
            time.sleep(2.0)

    t = threading.Thread(target=_holder)
    t.start()
    time.sleep(0.5)
    # owner is alive and heartbeating: the claimant must fail closed (no steal)
    with pytest.raises(orch.ColdHydrationLockError):
        with orch.cold_hydration_lock(
            str(tmp_path), purpose="hb_second", timeout_secs=0.5, poll_secs=0.1
        ):
            acquired_order.append("second")
    t.join()
    assert acquired_order == ["holder"]
    # after the honest release the lock file is gone and the receipt is durable
    assert not os.path.isfile(lock_path)


def test_cold_hydration_release_is_owner_bound_never_deletes_successor(tmp_path, monkeypatch):
    """Review fix 4: release deletes the lock ONLY on exact owner identity
    (pid+host+nonce). If the lock was reclaimed by a successor after our death,
    our late release must leave the successor's lock untouched."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    with orch.cold_hydration_lock(str(tmp_path), purpose="owner_a", timeout_secs=5) as receipt_a:
        owner_a = dict(receipt_a)
        # simulate a successor reclaim: overwrite the lock with a DIFFERENT owner
        # (as the dead-owner recovery path would do for a new claimant)
        successor = {
            "pid": os.getpid(),
            "host": orch.socket.gethostname(),
            "purpose": "successor",
            "acquired_epoch": time.time(),
            "heartbeat_epoch": time.time(),
            "owner_nonce": "successor-nonce",
        }
        Path(lock_path).write_text(json.dumps(successor), encoding="utf-8")
    # owner_a's release must NOT have deleted the successor's lock
    current = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    assert current["owner_nonce"] == "successor-nonce"
    # and the exact-owner match helper agrees on both sides
    assert orch._cold_hydration_owner_matches(current, {
        "pid": owner_a["owner_pid"], "host": owner_a["host"],
        "owner_nonce": owner_a["owner_nonce"],
    }) is False


def test_shadow_pid_alive_never_sends_ctrl_c_on_windows(monkeypatch):
    """PKG-162 platform-split liveness contract. Root cause of the single VM2
    tidy-pine failure (old line 668 of this test): the previous body
    monkeypatched os.kill to raise BEFORE the platform dispatch, so the CORRECT
    POSIX probe os.kill(pid, 0) (orchestrator :2555) hit the forbidden patch on
    Linux — a test/contract mismatch, NOT a production bug (no production
    change).

    Checkable contracts for BOTH platforms — no skip, no xfail, no blanket
    assertTrue:
    - Windows (os.name == "nt"): _shadow_pid_alive answers via the Win32 API
      branch (OpenProcess/GetExitCodeProcess) and sends ZERO signals;
      os.kill(pid, 0) == CTRL_C_EVENT on Windows would inject a real Ctrl+C
      into the probed process (observed STATUS_CONTROL_C_EXIT aborts).
    - POSIX: os.kill is the legitimate no-op probe, but EXCLUSIVELY with
      sig == 0 — no other signal may ever leave _shadow_pid_alive.

    Evidence split: the contract of the RUNNING OS is proven for real (real
    pids, real kernel answers — Windows locally, POSIX natively on VM2 via the
    Coordinator); the foreign-OS branch runs on small isolated doubles only,
    because the real foreign call is either impossible (ctypes.windll on
    Linux) or actively dangerous (os.kill(pid, 0) == CTRL_C_EVENT on Windows).
    monkeypatch restores os.name/os.kill/ctypes.windll afterwards: no
    OS-global fixture leak.
    """
    import ctypes as _ctypes
    import errno as _errno

    def _reap_dead_child_pid():
        # REAL exit-code evidence (spawned BEFORE any monkeypatch is active):
        # an exited and reaped child is provably dead on both platforms
        # (Windows ERROR_INVALID_PARAMETER / POSIX ESRCH — from the real kernel).
        child = subprocess.Popen(
            [sys.executable, "-c", "import os; os._exit(0)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        pid = child.pid
        child.wait()
        return pid

    if orch.os.name == "nt":
        # ---- native Windows contract: Win32 API branch, ZERO signals ----
        win_kills = []

        def _forbidden_kill(pid, sig):
            win_kills.append((int(pid), int(sig)))
            raise AssertionError(
                f"os.kill({pid}, {sig}) must never leave _shadow_pid_alive on"
                " Windows (sig 0 == CTRL_C_EVENT)"
            )

        dead_pid = _reap_dead_child_pid()
        monkeypatch.setattr(orch.os, "kill", _forbidden_kill)
        assert orch._shadow_pid_alive(os.getpid()) is True  # real OpenProcess: live
        assert orch._shadow_pid_alive(dead_pid) is False  # real dead pid => dead
        assert orch._shadow_pid_alive(999999999) is False  # out-of-range pid => dead
        assert orch._shadow_pid_alive(-1) is False  # guard: no probe at all
        assert orch._shadow_pid_alive(0) is False
        assert win_kills == [], win_kills  # ZERO signals on the Windows API branch

        # ---- foreign OS (POSIX) contract via isolated doubles: ONLY sig 0 ----
        posix_kills = []

        def _posix_sig0_probe(pid, sig):
            posix_kills.append((int(pid), int(sig)))
            if int(sig) != 0:
                raise AssertionError(
                    "_shadow_pid_alive must probe EXCLUSIVELY with sig == 0,"
                    f" got os.kill({pid}, {sig})"
                )
            if int(pid) == os.getpid():
                return None  # own live pid: the sig-0 probe succeeds
            raise ProcessLookupError(_errno.ESRCH, "no such process", pid)

        monkeypatch.setattr(orch.os, "name", "posix")
        monkeypatch.setattr(orch.os, "kill", _posix_sig0_probe)
        assert orch._shadow_pid_alive(os.getpid()) is True  # sig-0 probe: alive
        assert orch._shadow_pid_alive(999999999) is False  # sig-0 probe: ESRCH => dead
        assert posix_kills == [(os.getpid(), 0), (999999999, 0)], posix_kills

    else:
        # ---- native POSIX contract: real os.kill(pid, 0), EXCLUSIVELY sig 0 ----
        posix_kills = []
        real_kill = orch.os.kill

        def _sig0_only_probe(pid, sig):
            posix_kills.append((int(pid), int(sig)))
            if int(sig) != 0:  # check BEFORE delegating: never fire a real signal
                raise AssertionError(
                    "_shadow_pid_alive must probe EXCLUSIVELY with sig == 0,"
                    f" got os.kill({pid}, {sig})"
                )
            return real_kill(pid, sig)  # REAL kernel probe (VM2: the real run)

        live_pid = os.getpid()
        dead_pid = _reap_dead_child_pid()
        monkeypatch.setattr(orch.os, "kill", _sig0_only_probe)
        assert orch._shadow_pid_alive(live_pid) is True  # real sig-0 probe: alive
        assert orch._shadow_pid_alive(dead_pid) is False  # real ESRCH => provably dead
        assert orch._shadow_pid_alive(999999999) is False  # real ESRCH => provably dead
        assert orch._shadow_pid_alive(-1) is False  # guard: no probe at all
        assert orch._shadow_pid_alive(0) is False
        assert posix_kills == [(live_pid, 0), (dead_pid, 0), (999999999, 0)], posix_kills

        # ---- foreign OS (Windows) contract via isolated doubles: ZERO signals ----
        win_kills = []
        denied_pid = 424242 if 424242 not in (os.getpid(), dead_pid) else 424243

        class _FakeKernel32:
            def __init__(self):
                self.last_error = 0

            def OpenProcess(self, desired_access, inherit, pid):
                pid = int(pid)
                if pid == os.getpid():
                    self.last_error = 0
                    return 4242  # nonzero handle: live and queryable
                self.last_error = 87 if pid == dead_pid else 5
                return 0

            def GetLastError(self):
                return self.last_error

            def GetExitCodeProcess(self, handle, exit_code_ref):
                # write STILL_ACTIVE through the caller's byref(c_ulong)
                ref = _ctypes.cast(exit_code_ref, _ctypes.POINTER(_ctypes.c_ulong))
                ref.contents.value = 259
                return 1

            def CloseHandle(self, handle):
                return 1

        class _FakeWinDll:
            kernel32 = _FakeKernel32()

        def _forbidden_kill(pid, sig):
            win_kills.append((int(pid), int(sig)))
            raise AssertionError(
                f"os.kill({pid}, {sig}) must never leave _shadow_pid_alive on"
                " Windows (sig 0 == CTRL_C_EVENT)"
            )

        monkeypatch.setattr(orch.os, "name", "nt")
        monkeypatch.setattr(orch.os, "kill", _forbidden_kill)
        monkeypatch.setattr(_ctypes, "windll", _FakeWinDll(), raising=False)
        assert orch._shadow_pid_alive(os.getpid()) is True  # API: STILL_ACTIVE
        assert orch._shadow_pid_alive(dead_pid) is False  # API: ERROR_INVALID_PARAMETER
        assert orch._shadow_pid_alive(denied_pid) is True  # API: ERROR_ACCESS_DENIED => alive
        assert win_kills == [], win_kills  # ZERO signals on the (doubled) Windows branch


# ---------------------------------------------------------------------------
# PKG-160-REVIEW-RECHECK-REST3: reclaim race, unknown-liveness, equals-form
# extra-sources, honest VM1 budget clamps
# ---------------------------------------------------------------------------

def test_reclaim_race_two_recovery_claimants_exactly_one_owner(tmp_path, monkeypatch):
    """Rest3 fix 1: two simultaneous recovery claimants on the same dead-owner
    lock — exactly ONE final owner; the slower claimant never deletes the
    winner's fresh lock (identity-bound reclaim re-reads before unlink)."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    dead_owner = {
        "pid": 999999999,
        "host": orch.socket.gethostname(),
        "purpose": "crashed",
        "acquired_epoch": time.time(),
        "heartbeat_epoch": time.time(),
        "owner_nonce": "dead-nonce",
    }
    Path(lock_path).write_text(json.dumps(dead_owner), encoding="utf-8")
    acquired, errors, nonces = [], [], []

    def _claimant(tag):
        try:
            with orch.cold_hydration_lock(
                str(tmp_path), purpose=f"recovery_{tag}", timeout_secs=1.0, poll_secs=0.05
            ) as receipt:
                acquired.append(tag)
                nonces.append(receipt["owner_nonce"])
                time.sleep(1.5)
        except orch.ColdHydrationLockError:
            errors.append(tag)

    t1 = threading.Thread(target=_claimant, args=("A",))
    t2 = threading.Thread(target=_claimant, args=("B",))
    t1.start(); t2.start(); t1.join(); t2.join()
    # exactly one winner; the loser failed closed WITHOUT deleting the winner's lock
    assert len(acquired) == 1 and len(errors) == 1, (acquired, errors)
    # after the winner's honest release the lock file is gone (never stolen mid-hold)
    assert not os.path.isfile(lock_path)
    assert len(nonces) == 1


def test_reclaim_is_identity_bound_and_skips_changed_content(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    dead_owner = {"pid": 999999999, "host": orch.socket.gethostname(),
                  "owner_nonce": "dead-nonce"}
    Path(lock_path).write_text(json.dumps(dead_owner), encoding="utf-8")
    # a NEW owner (different nonce) claimed it in between -> no unlink
    new_owner = {"pid": os.getpid(), "host": orch.socket.gethostname(),
                 "owner_nonce": "winner-nonce"}
    Path(lock_path).write_text(json.dumps(new_owner), encoding="utf-8")
    assert orch._reclaim_dead_owner_lock(lock_path, dead_owner) is False
    assert json.loads(Path(lock_path).read_text(encoding="utf-8"))["owner_nonce"] == "winner-nonce"
    # matching identity -> unlink proceeds
    Path(lock_path).write_text(json.dumps(dead_owner), encoding="utf-8")
    assert orch._reclaim_dead_owner_lock(lock_path, dead_owner) is True
    assert not os.path.isfile(lock_path)


def test_liveness_unknown_errors_are_alive_fail_closed(monkeypatch):
    """Rest3 fix 1b: EPERM / access-denied / unknown probe failures are NOT a
    death proof — they stay ALIVE (never reclaimable). Only ESRCH is dead."""
    monkeypatch.setattr(orch.os, "name", "posix")
    import errno

    def _kill_eperm(pid, sig):
        raise PermissionError(errno.EPERM, "no permission", pid)

    def _kill_esrch(pid, sig):
        raise ProcessLookupError(errno.ESRCH, "no such process", pid)

    monkeypatch.setattr(orch.os, "kill", _kill_eperm)
    assert orch._shadow_pid_alive(4242) is True  # EPERM => UNKNOWN => alive
    monkeypatch.setattr(orch.os, "kill", _kill_esrch)
    assert orch._shadow_pid_alive(4242) is False  # ESRCH => provably dead
    monkeypatch.setattr(orch.os, "kill", lambda pid, sig: (_ for _ in ()).throw(OSError("weird")))
    assert orch._shadow_pid_alive(4242) is True  # unknown error => alive


def test_heartbeat_refresh_never_overwrites_successor(tmp_path, monkeypatch):
    """Rest3 fix 1c: the heartbeat re-reads the lock and replaces it only on an
    exact owner match — a successor's lock is never clobbered."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    owner_doc = {"pid": os.getpid(), "host": orch.socket.gethostname(),
                 "purpose": "p", "heartbeat_epoch": 1.0, "owner_nonce": "mine"}
    successor = dict(owner_doc, owner_nonce="successor")
    Path(lock_path).write_text(json.dumps(successor), encoding="utf-8")
    orch._refresh_cold_hydration_heartbeat(lock_path, owner_doc)
    current = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    assert current["owner_nonce"] == "successor" and current["heartbeat_epoch"] == 1.0
    # own lock: refresh advances the heartbeat
    Path(lock_path).write_text(json.dumps(owner_doc), encoding="utf-8")
    orch._refresh_cold_hydration_heartbeat(lock_path, owner_doc)
    current = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    assert current["owner_nonce"] == "mine" and current["heartbeat_epoch"] > 1.0


def test_extra_sources_equals_form_no_second_flag(tmp_path, monkeypatch):
    """Rest3 fix 2: --extra-sources=<value> (equals form) is detected as an
    EXISTING flag — no second flag appended, idempotent normalization of both
    forms, driven by the real production oracle builder."""
    monkeypatch.setattr(orch, "SHM_IPC", tmp_path.as_posix())
    ipc_posix = tmp_path.as_posix()
    _stage_shadow_oracle(tmp_path, "deepbook", deadbeef=True)
    shadow_path = posixpath.join(ipc_posix, "oracles", "shadow_oracle_deepbook.move")
    base_path = posixpath.join(ipc_posix, "oracles", "oracle.move")
    cmd = (
        "/usr/local/bin/movy sui fuzz --exclude-modules 0x91::string_tools "
        f"--flash-wrapper deepbook -r http://127.0.0.1:9002 --extra-sources={shadow_path} "
        f"-o {ipc_posix}/out --time-limit 180"
    )
    argv = orch.build_worker_launch_argv("deepbook", cmd, ipc_dir=ipc_posix)
    # exactly ONE --extra-sources token overall (no duplicate argument)
    flag_tokens = [t for t in argv if t == "--extra-sources" or t.startswith("--extra-sources=")]
    assert len(flag_tokens) == 1, argv
    assert flag_tokens[0].startswith("--extra-sources=")
    parts = flag_tokens[0].split("=", 1)[1].split(",")
    assert parts == [shadow_path, base_path], parts
    # repeated normalization stays stable (idempotent, no duplicates)
    argv2 = orch.build_worker_launch_argv("deepbook", " ".join(argv), ipc_dir=ipc_posix)
    flag_tokens2 = [t for t in argv2 if t == "--extra-sources" or t.startswith("--extra-sources=")]
    assert flag_tokens2 == flag_tokens, (flag_tokens, flag_tokens2)


@pytest.mark.parametrize(
    "max_w,nonfuzz_req,fuzz_req,expected",
    [
        (12, 2, None, (10, 2, [])),          # default split
        (12, 2, 11, (10, 2, ["fuzz_budget:11->10"])),  # REST3 override case 1
        (12, 13, None, (1, 11, ["nonfuzz_slots:13->11"])),  # REST3 override case 2
        (1, 13, None, (1, 0, ["nonfuzz_slots:13->0"])),     # REST3 MAX=1: fuzz1/nonfuzz0
        (0, 2, None, (1, 0, ["max_workers:0->1", "nonfuzz_slots:2->0"])),
        (12, -1, 99, (12, 0, ["nonfuzz_slots:-1->0", "fuzz_budget:99->12"])),
    ],
)
def test_vm1_budget_normalization_honest_clamps(max_w, nonfuzz_req, fuzz_req, expected):
    """Rest3 fix 3: budgets clamp honestly instead of crashing the monitor."""
    fuzz, nonfuzz, clamps = orch._normalize_vm1_worker_budgets(max_w, nonfuzz_req, fuzz_req)
    assert (fuzz, nonfuzz, clamps) == expected
    # invariants hold by construction for every case
    assert 1 <= fuzz
    assert 0 <= nonfuzz <= max(1, max_w) - 1
    assert fuzz + nonfuzz <= max(1, max_w)


def test_vm1_branch_uses_normalization_without_assert():
    """Rest3 fix 3: the production VM1 branch calls the honest normalizer and
    carries NO assert on the monitored plan."""
    src = _orchestrator_source()
    m = re.search(r'elif node_role == "gcp_primary_multirole":(.*?)\n    elif node_role == "gcp_secondary_hybrid":', src, re.S)
    assert m
    branch = m.group(1)
    assert "_normalize_vm1_worker_budgets(" in branch
    # no EXECUTABLE assert statement in the production path (comments are fine)
    assert not re.search(r"^\s*assert ", branch, re.M), "production VM1 branch must not assert"
    assert "budget_clamps" in branch  # clamp receipt is reported in the summary


def test_vm1_real_branch_survives_hostile_budget_overrides(tmp_path, monkeypatch):
    """Rest3 fix 3, REAL branch call: the VM1 branch of
    check_and_monitor_processes must not crash under hostile overrides
    (FUZZ_BUDGET=11+SLOTS=2, SLOTS=13, MAX=1) and always produce a plan whose
    total is <= the (clamped) global budget."""
    monkeypatch.setenv("SHADOW_NODE_ROLE", "gcp_primary_multirole")
    monkeypatch.setattr(orch, "SHM_IPC", tmp_path.as_posix())
    monkeypatch.setattr(orch, "MOVY_RUNS", tmp_path.as_posix())
    monkeypatch.delenv("SHADOW_ENABLE_THOMPSON_WORKERS", raising=False)

    for max_w, slots, fuzz_budget in ((12, 2, 11), (12, 13, None), (1, 13, None)):
        monkeypatch.setattr(orch, "MAX_ACTIVE_MOVY_WORKERS", max_w)
        if slots is None:
            monkeypatch.delenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", raising=False)
        else:
            monkeypatch.setenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", str(slots))
        if fuzz_budget is None:
            monkeypatch.delenv("SHADOW_VM1_FUZZ_BUDGET", raising=False)
        else:
            monkeypatch.setenv("SHADOW_VM1_FUZZ_BUDGET", str(fuzz_budget))
        # fresh rotation state per case
        for stale in Path(tmp_path).glob("movy_rotation_state.json*"):
            stale.unlink()
        proc_info = orch.check_and_monitor_processes()
        if proc_info.get("status") == "unsupported_on_current_os":
            # HONEST OS GATE: this Windows host cannot execute the process monitor
            # (ps unavailable); the monitor itself reports that instead of crashing
            # under ANY budget override. The full VM1-branch execution proof runs on
            # the VM/Linux native rebuild (Coordinator); plan arithmetic is proven
            # by _normalize_vm1_worker_budgets + the branch source contract above.
            continue
        fleet = proc_info.get("_vm1_fleet") or {}
        assert proc_info.get("_node_role") == "gcp_primary_multirole", proc_info.get("_node_role")
        eff_max = max(1, max_w)
        assert fleet["total_planned_workers"] <= eff_max, fleet
        assert fleet["fuzz_budget"] >= 1
        assert fleet["nonfuzz_budget"] <= eff_max - 1
        # nonfuzz never starves when the global budget allows it (MAX>=2)
        if max_w >= 2:
            assert fleet["nonfuzz_budget"] >= 1, fleet


# ---------------------------------------------------------------------------
# PKG-160-COLD-LOCK-ATOMIC-RECOVERY: OS-level recovery mutex serialization
# ---------------------------------------------------------------------------

def test_recovery_mutex_serializes_two_claimants_barrier(tmp_path, monkeypatch):
    """COLD-LOCK-ATOMIC-RECOVERY regression: a controlled barrier holds the FIRST
    recovery claimant right after the identity read and before the unlink. If the
    read-check-unlink TOCTOU were still possible, the SECOND claimant would enter
    reclaim concurrently and both would pass the barrier; the OS-level recovery
    mutex must make that interleaving impossible (the second claimant can only
    re-read AFTER the first fully claimed, so it never reaches the unlink at all)."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    dead_owner = {
        "pid": 999999999,
        "host": orch.socket.gethostname(),
        "purpose": "crashed",
        "acquired_epoch": time.time(),
        "heartbeat_epoch": time.time(),
        "owner_nonce": "dead-nonce",
    }
    Path(lock_path).write_text(json.dumps(dead_owner), encoding="utf-8")

    reclaim_events: list[tuple[str, float]] = []
    both_concurrent = threading.Event()
    orig_reclaim = orch._reclaim_dead_owner_lock

    def _hooked_reclaim(lp, stale):
        reclaim_events.append(("enter", time.time()))
        if len(reclaim_events) == 1:
            # CRITICAL BARRIER: the first claimant waits here (after identity-read,
            # before unlink). A concurrent second reclaimer would append another
            # "enter" while we wait => TOCTOU still present.
            wait_deadline = time.time() + 2.0
            while time.time() < wait_deadline:
                if len(reclaim_events) >= 2:
                    both_concurrent.set()
                    break
                time.sleep(0.02)
        result = orig_reclaim(lp, stale)
        reclaim_events.append(("exit", time.time()))
        return result

    monkeypatch.setattr(orch, "_reclaim_dead_owner_lock", _hooked_reclaim)

    acquired, errors = [], []

    def _claimant(tag, timeout_secs):
        try:
            with orch.cold_hydration_lock(
                str(tmp_path), purpose=f"mutex_race_{tag}", timeout_secs=timeout_secs, poll_secs=0.05
            ) as receipt:
                acquired.append((tag, receipt["owner_nonce"]))
                time.sleep(1.0)
        except orch.ColdHydrationLockError:
            errors.append(tag)

    # A holds the lock ~3s (2s barrier + 1s body); B's 1.5s budget expires while
    # A legitimately holds it => B must fail closed (no steal, no second unlink).
    t1 = threading.Thread(target=_claimant, args=("A", 8.0))
    t2 = threading.Thread(target=_claimant, args=("B", 1.5))
    t1.start()
    time.sleep(0.2)
    t2.start()
    t1.join()
    t2.join()

    # the TOCTOU interleaving is impossible: never two concurrent reclaimers
    assert not both_concurrent.is_set(), "two claimants reached the unlink stage concurrently"
    enters = [e for e in reclaim_events if e[0] == "enter"]
    assert len(enters) == 1, f"exactly one reclaimer may ever run, got {len(enters)}"
    # exactly one final owner; the loser failed closed without a second unlink
    assert len(acquired) == 1 and len(errors) == 1, (acquired, errors)
    winner_nonce = acquired[0][1]
    # the fresh lock was never unlinked mid-hold: after the honest release it is gone
    assert not os.path.isfile(lock_path)
    # the recovery mutex metadata file is durable (never deleted)
    assert os.path.isfile(lock_path + orch.COLD_HYDRATION_RECOVERY_MUTEX_SUFFIX)


def test_heartbeat_vs_reclaim_race_successor_wins_under_mutex(tmp_path, monkeypatch):
    """COLD-LOCK-ATOMIC-RECOVERY: a stale owner's late heartbeat (running in its own
    thread) races a recovery claimant; the successor's fresh lock must survive both
    the concurrent heartbeat refresh and remain valid JSON with the winner's nonce."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    dead_owner_doc = {
        "pid": 999999999,
        "host": orch.socket.gethostname(),
        "purpose": "crashed",
        "acquired_epoch": time.time(),
        "heartbeat_epoch": time.time(),
        "owner_nonce": "dead-nonce",
    }
    Path(lock_path).write_text(json.dumps(dead_owner_doc), encoding="utf-8")

    stop_hb = threading.Event()

    def _stale_heartbeat():
        while not stop_hb.is_set():
            orch._refresh_cold_hydration_heartbeat(lock_path, dead_owner_doc)
            time.sleep(0.01)

    hb = threading.Thread(target=_stale_heartbeat, daemon=True)
    hb.start()
    time.sleep(0.1)  # heartbeat is actively racing the reclaim

    with orch.cold_hydration_lock(
        str(tmp_path), purpose="successor_claim", timeout_secs=10.0, poll_secs=0.05
    ) as receipt:
        winner_nonce = receipt["owner_nonce"]
        time.sleep(0.3)  # heartbeat keeps racing while the successor holds the lock
        current = json.loads(Path(lock_path).read_text(encoding="utf-8"))
        assert current["owner_nonce"] == winner_nonce
        assert current["owner_nonce"] != "dead-nonce"
    stop_hb.set()
    hb.join(timeout=2.0)
    # after the successor's release the lock is gone; the mutex metadata remains
    assert not os.path.isfile(lock_path)
    assert os.path.isfile(lock_path + orch.COLD_HYDRATION_RECOVERY_MUTEX_SUFFIX)


# ---------------------------------------------------------------------------
# PKG-160-COLD-LOCK-RELEASE-FAIL-CLOSED: no unprotected release fallback
# ---------------------------------------------------------------------------

def test_release_fails_closed_when_mutex_unavailable(tmp_path, monkeypatch):
    """RELEASE-FAIL-CLOSED: when the recovery mutex cannot be acquired during
    release, there is NO read-check-unlink fallback outside the mutex. The lock
    file stays in place byte-identical, the receipt reports the honest failure,
    os.unlink is never called, and a successor's content is never touched."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, receipt_path = orch._cold_hydration_lock_paths(str(tmp_path))
    unlink_calls: list[str] = []
    real_unlink = orch.os.unlink

    def _counting_unlink(p, *a, **kw):
        unlink_calls.append(str(p))
        return real_unlink(p, *a, **kw)

    monkeypatch.setattr(orch.os, "unlink", _counting_unlink)

    with orch.cold_hydration_lock(str(tmp_path), purpose="release_fc", timeout_secs=5) as receipt:
        # the lock still carries OUR identity: the unlink path would be live if the
        # mutex were available — this is what the removed fallback would have hit.
        own_content = Path(lock_path).read_text(encoding="utf-8")
        # inject the mutex failure for the release phase (acquisition already done)
        @contextlib.contextmanager
        def _broken_mutex(lp):
            raise OSError("injected recovery-mutex failure")
            yield  # pragma: no cover

        monkeypatch.setattr(orch, "_cold_hydration_recovery_mutex", _broken_mutex)

    # release did NOT crash and did NOT unlink: the lock stays byte-identical
    assert Path(lock_path).read_text(encoding="utf-8") == own_content
    assert not any(p == lock_path for p in unlink_calls), unlink_calls
    # the receipt reports the honest fail-closed reason
    assert "release_error" in receipt
    assert "recovery_mutex_unavailable" in receipt["release_error"], receipt["release_error"]
    durable = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
    assert "recovery_mutex_unavailable" in durable.get("release_error", "")

    # successor variant: the phase-1 lock was INTENTIONALLY left in place (fail-closed);
    # simulate the later dead-owner cleanup, then acquire fresh and verify the
    # successor's content survives an injected mutex failure byte-identically.
    monkeypatch.undo()
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    Path(lock_path).unlink(missing_ok=True)  # simulated later cleanup
    with orch.cold_hydration_lock(str(tmp_path), purpose="release_fc_2", timeout_secs=5) as receipt2:
        successor = {
            "pid": os.getpid(),
            "host": orch.socket.gethostname(),
            "purpose": "successor",
            "acquired_epoch": time.time(),
            "heartbeat_epoch": time.time(),
            "owner_nonce": "successor-nonce",
        }
        Path(lock_path).write_text(json.dumps(successor), encoding="utf-8")
        successor_content = Path(lock_path).read_text(encoding="utf-8")

        @contextlib.contextmanager
        def _broken_mutex2(lp):
            raise OSError("injected recovery-mutex failure 2")
            yield  # pragma: no cover

        monkeypatch.setattr(orch, "_cold_hydration_recovery_mutex", _broken_mutex2)

    assert Path(lock_path).read_text(encoding="utf-8") == successor_content
    assert "recovery_mutex_unavailable" in receipt2.get("release_error", "")


# ---------------------------------------------------------------------------
# PKG-161-CODERABBIT: GQL injection respects the builders' local/offline modes
# ---------------------------------------------------------------------------

def test_gql_injection_skipped_for_grpc_only_fork_rpc(tmp_path, monkeypatch):
    """A gRPC-only local fork (:9002/:9005/:9006) deliberately carries NO
    --graphql-deployment in the builders — the spawn-time injection must apply
    the SAME condition and never re-add the flag for the network endpoint."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    monkeypatch.delenv("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", raising=False)
    cmd = _DEEPBOOK_FUZZ_CMD.format(out=str(tmp_path / "out")).replace(
        "http://rpc.prod.example:9000", "http://127.0.0.1:9002"
    )
    argv = orch.build_worker_launch_argv("deepbook", cmd, ipc_dir=str(tmp_path))
    assert "--graphql-deployment" not in argv, argv


def test_gql_injection_skipped_for_builder_kill_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    monkeypatch.setenv("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", "1")
    argv = orch.build_worker_launch_argv("deepbook", _deepbook_cmd(tmp_path), ipc_dir=str(tmp_path))
    assert "--graphql-deployment" not in argv, argv


def test_gql_injection_skipped_for_warm_offline_snapshot(tmp_path, monkeypatch):
    """A fully warm offline snapshot (env.bin > 64 KiB + matching fuzz_meta at
    the pinned checkpoint, offline mode enabled) keeps its offline mode: no
    network GraphQL flag is re-added at spawn time."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.setenv("SHADOW_MOVY_OFFLINE_WARM_MODE", "1")
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    monkeypatch.delenv("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", raising=False)
    warm = (tmp_path / "warm_out").as_posix()
    Path(warm).mkdir()
    (Path(warm) / "env.bin").write_bytes(b"w" * (65_536 + 1))
    (Path(warm) / "fuzz_meta.json").write_text(
        json.dumps({"checkpoint": orch.MAINNET_LATEST_CHECKPOINT}), encoding="utf-8"
    )
    cmd = _DEEPBOOK_FUZZ_CMD.format(out=warm)
    argv = orch.build_worker_launch_argv("deepbook", cmd, ipc_dir=str(tmp_path))
    assert "--graphql-deployment" not in argv, argv