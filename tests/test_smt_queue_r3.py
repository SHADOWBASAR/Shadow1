"""CR-SMT-QUEUE-R3: canonical grounded-queue-root and peer-pull default semantics.

Offline regression tests for the CodeRabbit findings:

1. Peer-Pull default remote queue: the default must be the canonical PEER pair
   (durable prod IPC root ``/srv/shadow/prod/ipc/grounded_smt_queue`` + volatile SHM
   root ``/dev/shm/shadow_ipc/grounded_smt_queue``) and must NEVER be derived from
   local runtime/data overrides (``SHADOW_IPC_ROOT``/``SHADOW_IPC_DIR``/
   ``SHADOW_DATA_ROOT`` or the ``<data_root>/shm_ipc`` local fallback).
2. Racer finds Rust theorems without env overrides: producers
   (``rust_controller::stage_grounded_smt2_to_ipc_queue``,
   ``grounded_smt_queue_producer``, cross-VM queue sync) write into BOTH the durable
   prod IPC root and the volatile SHM root, so the default-mode reader scans every
   actually-produced root; explicit dir pins keep the exact legacy single-root scope.
3. The Movy L0-L9 engine's local runtime IPC fallback equals the racer's
   ``<data_root>/shm_ipc`` root so engine-produced theorems stay discoverable.

Offline only: no network, no /dev/shm writes, no mainnet, no DB mutation.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

GROUNDED_THEOREM = (
    ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=clmm_math function=checked_shlw\n"
    "(set-logic QF_BV)\n"
    "(declare-const x (_ BitVec 64))\n"
    "(assert (bvugt x #x0000000000000001))\n"
    "(check-sat)\n"
)
UNGROUNDED_THEOREM = "(set-logic QF_BV)\n(declare-const x (_ BitVec 64))\n(check-sat)\n"

PEER_DURABLE = "/srv/shadow/prod/ipc/grounded_smt_queue"
PEER_SHM = "/dev/shm/shadow_ipc/grounded_smt_queue"


def _load_module(rel_path: str, name: str):
    mod_path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def racer():
    return _load_module("scripts/real_dual_solver_smt_racer.py", "real_dual_solver_smt_racer_r3")


@pytest.fixture(scope="module")
def engine():
    return _load_module("scripts/shadow_movy_l0_l9_engine.py", "shadow_movy_l0_l9_engine_r3")


def _pin_racer_roots(monkeypatch, racer, *, primary, durable_root, shm_root, legacy, local_shm):
    """Hermetically pin every root the racer's default-mode discovery resolves."""
    monkeypatch.setattr(racer, "GROUNDED_SMT_QUEUE_DIR", str(primary))
    monkeypatch.setattr(racer, "SHM_DIR", str(local_shm))
    monkeypatch.setattr(racer, "SMT_DIR", str(legacy))
    monkeypatch.setattr(racer, "_DEFAULT_RAMFS", str(shm_root))
    monkeypatch.setattr(racer, "resolve_ipc_root", lambda: str(durable_root))


class TestCanonicalQueueRootDiscovery:
    def test_canonical_roots_are_primary_durable_and_shm_in_order(self, racer, tmp_path, monkeypatch):
        primary = tmp_path / "engine_ipc" / "grounded_smt_queue"
        monkeypatch.setattr(racer, "GROUNDED_SMT_QUEUE_DIR", str(primary))
        monkeypatch.setattr(racer, "resolve_ipc_root", lambda: "/srv/shadow/prod/ipc")
        monkeypatch.setattr(racer, "_DEFAULT_RAMFS", "/dev/shm/shadow_ipc")
        roots = racer.canonical_grounded_queue_roots()
        assert roots[0] == str(primary)
        # platform-independent canonical semantics (os.path.join separators differ on Windows)
        assert roots[1].replace("\\", "/") == "/srv/shadow/prod/ipc/grounded_smt_queue"
        assert roots[2].replace("\\", "/") == "/dev/shm/shadow_ipc/grounded_smt_queue"

    def test_canonical_roots_dedup_realpath_aliases(self, racer, tmp_path, monkeypatch):
        shm_root = tmp_path / "shadow_ipc"
        queue = shm_root / "grounded_smt_queue"
        monkeypatch.setattr(racer, "GROUNDED_SMT_QUEUE_DIR", str(queue))
        monkeypatch.setattr(racer, "resolve_ipc_root", lambda: str(shm_root))
        monkeypatch.setattr(racer, "_DEFAULT_RAMFS", str(shm_root))
        assert racer.canonical_grounded_queue_roots() == [str(queue)]

    def test_default_mode_reads_all_actually_produced_roots(self, racer, tmp_path, monkeypatch):
        primary = tmp_path / "primary_ipc" / "grounded_smt_queue"
        durable_root = tmp_path / "srv_prod_ipc"
        durable = durable_root / "grounded_smt_queue"
        shm_root = tmp_path / "dev_shm_ipc"
        shm = shm_root / "grounded_smt_queue"
        local_shm = tmp_path / "local_shm"
        legacy = tmp_path / "movy_runs" / "smt_queue"
        for directory in (primary, durable, shm, local_shm, legacy):
            directory.mkdir(parents=True)
        (primary / "cetus_primary.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (durable / "cetus_rust_durable.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (shm / "navi_shm.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (legacy / "deepbook_legacy.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (durable_root / "rootdrop.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (shm / "ungrounded.smt2").write_text(UNGROUNDED_THEOREM, encoding="utf-8")

        _pin_racer_roots(
            monkeypatch, racer,
            primary=primary, durable_root=durable_root, shm_root=shm_root,
            legacy=legacy, local_shm=local_shm,
        )

        grounded, rejected = racer.discover_grounded_smt_files()
        assert {Path(p).name for p in grounded} == {
            "cetus_primary.smt2",
            "cetus_rust_durable.smt2",
            "navi_shm.smt2",
            "deepbook_legacy.smt2",
            "rootdrop.smt2",
        }
        assert rejected == 1

    def test_no_env_vm_scenario_finds_rust_theorems_in_ipc_root(self, racer, tmp_path, monkeypatch):
        """Exact CodeRabbit scenario: no env on a VM -> the racer's SHM default points at
        the volatile root while rust_controller writes the durable prod IPC root
        (storage-isolated: no SHM mirror). Before CR-SMT-QUEUE-R3 this found nothing."""
        durable_root = tmp_path / "srv_prod_ipc"
        shm_root = tmp_path / "dev_shm_ipc"
        legacy = tmp_path / "movy_runs" / "smt_queue"
        for directory in (durable_root / "grounded_smt_queue", shm_root / "grounded_smt_queue", legacy):
            directory.mkdir(parents=True)
        (durable_root / "grounded_smt_queue" / "rust_only_theorem.smt2").write_text(
            GROUNDED_THEOREM, encoding="utf-8"
        )

        _pin_racer_roots(
            monkeypatch, racer,
            primary=shm_root / "grounded_smt_queue", durable_root=durable_root,
            shm_root=shm_root, legacy=legacy, local_shm=shm_root,
        )

        grounded, rejected = racer.discover_grounded_smt_files()
        assert {Path(p).name for p in grounded} == {"rust_only_theorem.smt2"}
        assert rejected == 0

    def test_systemd_env_scenario_finds_shm_mirror_theorems(self, racer, tmp_path, monkeypatch):
        """systemd SHADOW_IPC_DIR=/srv/shadow/prod/ipc -> the primary queue is the durable
        root while rust/grounded_smt_queue_producer also mirror into the volatile SHM root."""
        durable_root = tmp_path / "srv_prod_ipc"
        shm_root = tmp_path / "dev_shm_ipc"
        legacy = tmp_path / "movy_runs" / "smt_queue"
        for directory in (durable_root / "grounded_smt_queue", shm_root / "grounded_smt_queue", legacy):
            directory.mkdir(parents=True)
        (shm_root / "grounded_smt_queue" / "mirror_theorem.smt2").write_text(
            GROUNDED_THEOREM, encoding="utf-8"
        )

        _pin_racer_roots(
            monkeypatch, racer,
            primary=durable_root / "grounded_smt_queue", durable_root=durable_root,
            shm_root=shm_root, legacy=legacy, local_shm=durable_root,
        )

        grounded, rejected = racer.discover_grounded_smt_files()
        assert {Path(p).name for p in grounded} == {"mirror_theorem.smt2"}
        assert rejected == 0

    def test_explicit_pins_keep_legacy_single_root_scope(self, racer, tmp_path, monkeypatch):
        """Explicit dir pins (existing callers/tests) must not pick up canonical-root files."""
        pinned_q = tmp_path / "pinned" / "grounded_smt_queue"
        pinned_shm = tmp_path / "pinned_shm"
        pinned_legacy = tmp_path / "pinned_legacy"
        durable_root = tmp_path / "srv_prod_ipc"
        shm_root = tmp_path / "dev_shm_ipc"
        for directory in (
            pinned_q, pinned_shm, pinned_legacy,
            durable_root / "grounded_smt_queue", shm_root / "grounded_smt_queue",
        ):
            directory.mkdir(parents=True)
        (pinned_q / "cetus_pinned.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (pinned_legacy / "deepbook_legacy.smt2").write_text(GROUNDED_THEOREM, encoding="utf-8")
        (durable_root / "grounded_smt_queue" / "stray_durable.smt2").write_text(
            GROUNDED_THEOREM, encoding="utf-8"
        )
        (shm_root / "grounded_smt_queue" / "ungrounded_stray.smt2").write_text(
            UNGROUNDED_THEOREM, encoding="utf-8"
        )

        _pin_racer_roots(
            monkeypatch, racer,
            primary=pinned_q, durable_root=durable_root, shm_root=shm_root,
            legacy=pinned_legacy, local_shm=pinned_shm,
        )

        grounded, rejected = racer.discover_grounded_smt_files(
            grounded_queue_dir=str(pinned_q),
            shm_dir=str(pinned_shm),
            smt_dir=str(pinned_legacy),
        )
        assert {Path(p).name for p in grounded} == {"cetus_pinned.smt2", "deepbook_legacy.smt2"}
        assert rejected == 0

    def test_default_mode_race_cycle_races_ipc_root_only_theorem(self, racer, tmp_path, monkeypatch):
        durable_root = tmp_path / "srv_prod_ipc"
        shm_root = tmp_path / "dev_shm_ipc"
        runs = tmp_path / "movy_runs"
        legacy = runs / "smt_queue"
        for directory in (durable_root / "grounded_smt_queue", shm_root / "grounded_smt_queue", legacy):
            directory.mkdir(parents=True)
        (durable_root / "grounded_smt_queue" / "cetus_durable.smt2").write_text(
            GROUNDED_THEOREM, encoding="utf-8"
        )

        _pin_racer_roots(
            monkeypatch, racer,
            primary=shm_root / "grounded_smt_queue", durable_root=durable_root,
            shm_root=shm_root, legacy=legacy, local_shm=shm_root,
        )
        monkeypatch.setattr(racer, "MOVY_RUNS_DIR", str(runs))
        monkeypatch.setattr(racer, "METRICS_PATH", str(runs / "solver_racing_metrics.json"))
        monkeypatch.setattr(racer, "LOG_PATH", str(runs / "solver_worker.log"))
        monkeypatch.setattr(racer, "SHM_WITNESS_PATH", str(shm_root / "solver_witnesses.json"))

        witness = "#x" + f"{(1 << 192):064x}"

        def _fake_race(path: str):
            return (
                {
                    "solver": "cvc5-1.4.2", "status": "SAT", "elapsed_ms": 2.0, "returncode": 0,
                    "witness_hex": [witness], "raw_output": "sat",
                },
                {
                    "solver": "z3-4.11.2", "status": "SAT", "elapsed_ms": 3.0, "returncode": 0,
                    "witness_hex": [witness], "raw_output": "sat",
                },
            )

        monkeypatch.setattr(racer, "race_smt2", _fake_race)
        metrics = racer._empty_grounded_metrics("cvc5-test", "z3-test")
        res = racer.run_grounded_race_cycle(metrics, {}, now_ts=1000.0)
        assert res["raced"] == 1
        assert res["sat_added"] == 1
        saved = json.loads((runs / "solver_racing_metrics.json").read_text(encoding="utf-8"))
        assert saved["total_races"] == 1
        assert saved["recent_races"][0]["grounded"] is True


class TestPeerPullDefaultSemantics:
    def _clear_peer_env(self, monkeypatch):
        for var in (
            "SHADOW_SMT_RACER_PEER_QUEUE",
            "SHADOW_IPC_ROOT",
            "SHADOW_IPC_DIR",
            "SHADOW_DATA_ROOT",
            "SHADOW_BASE_DIR",
            "SHADOW_GROUNDED_SMT_QUEUE",
        ):
            monkeypatch.delenv(var, raising=False)

    def test_default_peer_queues_are_canonical_and_override_free(self, racer, monkeypatch, tmp_path):
        self._clear_peer_env(monkeypatch)
        poison = str(tmp_path)  # local runtime/data overrides must never leak into the default
        monkeypatch.setenv("SHADOW_IPC_DIR", poison + "/ipc")
        monkeypatch.setenv("SHADOW_IPC_ROOT", poison + "/root")
        monkeypatch.setenv("SHADOW_DATA_ROOT", poison)
        queues = racer.resolve_peer_pull_queues()
        assert queues == (PEER_DURABLE, PEER_SHM)
        assert all(not queue.startswith(poison) for queue in queues)

    def test_default_peer_queues_without_any_env(self, racer, monkeypatch):
        self._clear_peer_env(monkeypatch)
        assert racer.resolve_peer_pull_queues() == (PEER_DURABLE, PEER_SHM)
        assert racer.resolve_peer_pull_queues(env={}) == (PEER_DURABLE, PEER_SHM)

    def test_explicit_peer_queue_override_pins_single_remote_path(self, racer, monkeypatch):
        self._clear_peer_env(monkeypatch)
        monkeypatch.setenv("SHADOW_SMT_RACER_PEER_QUEUE", "/custom/peer/grounded_smt_queue/")
        assert racer.resolve_peer_pull_queues() == ("/custom/peer/grounded_smt_queue",)
        assert racer.resolve_peer_pull_queues(
            env={"SHADOW_SMT_RACER_PEER_QUEUE": " /x/y/ "}
        ) == ("/x/y",)

    def _pull_harness(self, monkeypatch, racer, tmp_path):
        dest = tmp_path / "local_grounded_queue"
        dest.mkdir(parents=True)
        monkeypatch.setattr(racer, "PEER_PULL_HOST", "10.40.1.4")
        monkeypatch.setattr(racer, "PEER_PULL_USER", "azureuser")
        monkeypatch.setattr(racer, "PEER_PULL_KEY", "")
        monkeypatch.setattr(racer, "GROUNDED_SMT_QUEUE_DIR", str(dest))
        monkeypatch.setattr(
            racer.shutil, "which", lambda name: "/usr/bin/rsync" if name == "rsync" else None
        )
        calls: list[list[str]] = []

        class _Proc:
            returncode = 0
            stderr = ""
            stdout = ""

        def _fake_run(cmd, **_kwargs):
            calls.append(list(cmd))
            return _Proc()

        monkeypatch.setattr(racer.subprocess, "run", _fake_run)
        return dest, calls

    def test_pull_rsyncs_both_canonical_remote_queues_despite_local_overrides(
        self, racer, tmp_path, monkeypatch
    ):
        dest, calls = self._pull_harness(monkeypatch, racer, tmp_path)
        self._clear_peer_env(monkeypatch)
        monkeypatch.setenv("SHADOW_IPC_DIR", str(tmp_path / "poison_ipc"))
        metrics: dict = {}
        status = racer.pull_peer_grounded_queue_once(metrics)
        remotes = [cmd[-2] for cmd in calls]
        assert remotes == [
            "azureuser@10.40.1.4:" + PEER_DURABLE + "/",
            "azureuser@10.40.1.4:" + PEER_SHM + "/",
        ]
        for cmd in calls:
            assert cmd[:5] == ["rsync", "-a", "--timeout=20", "--max-size=4M", "-e"]
            assert cmd[5].startswith("ssh -p ")
            assert cmd[-1] == str(dest) + "/"
        assert status["rc"] == 0
        assert status["queues"] == [PEER_DURABLE, PEER_SHM]
        assert status["pulled_new_files"] == 0
        assert metrics["peer_pull"]["queues"] == [PEER_DURABLE, PEER_SHM]
        assert "last_pull_ts" in metrics["peer_pull"]

    def test_pull_with_explicit_override_uses_single_remote_queue(self, racer, tmp_path, monkeypatch):
        dest, calls = self._pull_harness(monkeypatch, racer, tmp_path)
        self._clear_peer_env(monkeypatch)
        monkeypatch.setenv("SHADOW_SMT_RACER_PEER_QUEUE", "/peer/custom/grounded_smt_queue")
        status = racer.pull_peer_grounded_queue_once({})
        assert len(calls) == 1
        assert calls[0][-2] == "azureuser@10.40.1.4:/peer/custom/grounded_smt_queue/"
        assert calls[0][-1] == str(dest) + "/"
        assert status["rc"] == 0
        assert status["queues"] == ["/peer/custom/grounded_smt_queue"]

    def test_pull_disabled_without_peer_host(self, racer, monkeypatch):
        monkeypatch.setattr(racer, "PEER_PULL_HOST", "")
        metrics: dict = {}
        status = racer.pull_peer_grounded_queue_once(metrics)
        assert status["enabled"] is False
        assert status["rc"] is None
        assert status["pulled_new_files"] == 0
        assert "peer_pull" not in metrics

    def test_pull_records_transport_failure_without_raising(self, racer, tmp_path, monkeypatch):
        dest, calls = self._pull_harness(monkeypatch, racer, tmp_path)
        self._clear_peer_env(monkeypatch)

        def _boom(cmd, **_kwargs):
            calls.append(list(cmd))
            raise OSError("transport down")

        monkeypatch.setattr(racer.subprocess, "run", _boom)
        metrics: dict = {}
        status = racer.pull_peer_grounded_queue_once(metrics)
        assert len(calls) == 2
        assert status["rc"] == -2
        assert PEER_DURABLE in status["error"]
        assert PEER_SHM in status["error"]
        assert status["pulled_new_files"] == 0
        assert metrics["peer_pull"]["rc"] == -2


class TestEngineLocalIpcFallback:
    def test_engine_local_runtime_root_equals_racer_local_root(self, engine, racer):
        engine_local = engine._resolve_local_runtime_ipc_root()
        assert engine_local == os.path.join(engine._DEFAULT_DATA_ROOT, "shm_ipc")
        assert engine_local == os.path.join(racer.BASE_DIR, "shm_ipc")

    def test_engine_ipc_dir_resolution_tiers(self, engine, monkeypatch):
        monkeypatch.delenv("SHADOW_IPC_DIR", raising=False)
        monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
        monkeypatch.setenv("SHADOW_IPC_DIR", "/explicit/ipc")
        monkeypatch.setenv("SHADOW_IPC_ROOT", "/explicit/root")
        assert engine._resolve_engine_ipc_dir() == "/explicit/ipc"
        monkeypatch.delenv("SHADOW_IPC_DIR")
        assert engine._resolve_engine_ipc_dir() == "/explicit/root"
        monkeypatch.delenv("SHADOW_IPC_ROOT")
        assert engine._resolve_engine_ipc_dir(has_ramfs=True) == engine._DEFAULT_IPC_RAMFS
        local_root = engine._resolve_local_runtime_ipc_root()
        assert engine._resolve_engine_ipc_dir(has_ramfs=False) == local_root
        assert local_root.endswith("shm_ipc")

    def test_engine_written_theorem_is_racer_discoverable(self, engine, racer, tmp_path):
        shm_root = tmp_path / "shm_ipc"
        queue = shm_root / "grounded_smt_queue"
        queue.mkdir(parents=True)
        legacy = tmp_path / "legacy_smt_queue"
        legacy.mkdir()
        engine.MovyOfflineEngine._atomic_write_text(
            str(queue / "cetus_clmm__INV-CETUS-001.smt2"), GROUNDED_THEOREM
        )
        grounded, rejected = racer.discover_grounded_smt_files(
            grounded_queue_dir=str(queue),
            shm_dir=str(shm_root),
            smt_dir=str(legacy),
        )
        assert {Path(p).name for p in grounded} == {"cetus_clmm__INV-CETUS-001.smt2"}
        assert rejected == 0
