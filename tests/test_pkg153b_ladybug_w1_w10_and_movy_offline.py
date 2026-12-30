"""PKG-153B isolated regression tests; no production paths or network writes."""
from __future__ import annotations

import hashlib
import json
import shlex
import sys
from pathlib import Path

import pytest

from scripts.ops import shadow_multi_graph_feedback_daemon as daemon
from scripts.ops import generate_rich_kuzu_l2_arrow_and_index as generator
from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.ops import seed_local_parallax_fork_and_master_env as seeder


def _sui_digest(seed: int) -> str:
    """Deterministic base58 encoding of a non-zero 32-byte fixture digest."""
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    value = int.from_bytes(bytes([seed]) * 32, "big")
    encoded = ""
    while value:
        value, remainder = divmod(value, 58)
        encoded = alphabet[remainder] + encoded
    assert len(seeder.parallax.decode_base58_digest_32(encoded)) == 32
    return encoded


def _write_local_hydration_receipt(
    path: Path,
    *,
    checkpoint: int,
    rpc_url: str,
    entries: list[dict],
    hydration_digest: str | None = None,
) -> None:
    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for entry in sorted(
        entries, key=lambda item: (item["object_id"], item["version"], item["digest"])
    ):
        hasher.update(
            f"{entry['object_id']}|{entry['version']}|{entry['digest']}\n".encode("utf-8")
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checkpoint": checkpoint,
                "rpc_url": rpc_url,
                "source_mode": "LOCAL_GRPC_HYDRATED",
                "hydrated_count": 1,
                "requested_count": 1,
                "hydrated_objects": entries,
                "hydration_digest_sha256": hydration_digest or hasher.hexdigest(),
                "timestamp_utc": "2026-12-26T15:00:00Z",
            }
        ),
        encoding="utf-8",
    )


def test_fact_dedup_key_preserves_distinct_functions_with_shared_pattern():
    first = {
        "target": "Cetus::pool::swap",
        "module": "pool",
        "protocol": "Cetus",
        "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "defect_class": "CAP-01",
        "pattern_id": "PAT_SHARED",
    }
    second = dict(first, target="Cetus::pool::repay")
    assert daemon._fact_dedup_key(first) != daemon._fact_dedup_key(second)
    assert daemon._fact_dedup_key(first) == (
        "cetus::pool::swap|pool|cetus|W1_UNCHECKED_SHARED_OBJECT|CAP-01|PAT_SHARED"
    )


class _Result:
    def __init__(self, rows):
        self._rows = [list(row) for row in rows]
        self._index = 0

    def has_next(self):
        return self._index < len(self._rows)

    def get_next(self):
        row = self._rows[self._index]
        self._index += 1
        return row

    def close(self):
        return None


class _Connection:
    def __init__(self):
        self.queries = []

    def execute(self, query):
        self.queries.append(query)
        if query.startswith("LOAD "):
            return _Result([])
        if "CALLS_CPG" in query:
            return _Result([("Cetus", "pool", "swap", "cpg-target")])
        if "WRAPS_OBJECT" in query:
            return _Result([("Cetus", "pool", "swap", "wrapped")])
        for relation in (
            "WRITES_SHARED", "READS_FEED", "GUARDS", "TAKES_CAP", "CHECKS_SENDER"
        ):
            if relation in query:
                return _Result([("Cetus", "pool", "swap", relation.lower())])
        if "MATCH (p:ProgramNode)" in query:
            return _Result([("Cetus", "pool", "repay")])
        if "MATCH (c:CpgNode)" in query:
            return _Result([
                ("Cetus", "pool", "swap"),
                ("Cetus", "pool", "repay"),
            ])
        return _Result([])

    def close(self):
        return None


class _Database:
    def __init__(self, path, read_only):
        self.path = path
        self.read_only = read_only
        self.connection = _Connection()

    def close(self):
        return None


class _LadybugModule:
    def __init__(self):
        self.databases = []

    def Database(self, path, read_only=False):
        db = _Database(path, read_only)
        self.databases.append(db)
        return db

    def Connection(self, db):
        return db.connection


def test_ladybug_readonly_graph_relations_and_unique_w_pattern_ids(tmp_path, monkeypatch):
    module = _LadybugModule()
    monkeypatch.delitem(sys.modules, "kuzu", raising=False)

    def fake_import(name):
        if name == "ladybug":
            return module
        raise ImportError(name)

    monkeypatch.setattr(generator.importlib, "import_module", fake_import)
    db_path = tmp_path / "ladybug_cpg_v27.lbug"
    db_path.write_bytes(b"fixture")
    projection = generator._extract_graph_grounded_l2(db_path)
    assert module.databases and all(db.read_only is True for db in module.databases)
    assert projection["backend"] == "ladybug"
    assert {fact["relation"] for fact in projection["facts"]} >= set(
        generator.GRAPH_RELATION_W_HINTS
    )

    monkeypatch.setattr(generator, "_extract_auxiliary_l2_triples", lambda extra_roots=None: [])
    monkeypatch.setattr(
        generator, "CORE_PROTOCOL_FUNCTIONS", {"Cetus": {"pool": ["swap", "repay"]}}
    )
    rows, _index, summary = generator.build_rich_l2_dataset(db_path)
    assert summary["l2_backend"] == "ladybug"
    assert summary["graph_grounded_facts"] >= 7
    assert generator._stable_l2_pattern_id("Cetus", "pool", "swap", "W1") != (
        generator._stable_l2_pattern_id("Cetus", "pool", "repay", "W1")
    )
    assert len({row["pattern_id"] for row in rows}) >= 2


def _flags(command):
    tokens = shlex.split(command)
    result = {}
    for index, token in enumerate(tokens[:-1]):
        if token.startswith("--"):
            result[token] = tokens[index + 1]
    return result


def test_movy_target_scope_and_offline_warm_mode(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_MOVY_OFFLINE_WARM_MODE", raising=False)
    normal = _flags(orchestrator.get_harvested_onchain_args("cetus_clmm"))
    assert normal["--include-packages"]
    assert normal["--exclude-packages"] == "0x1,0x2,0x3"
    assert "--objects" in normal
    assert normal["--histories"]

    hydrated = tmp_path / "hydrated"
    shm = tmp_path / "shm"
    hydrated.mkdir()
    (hydrated / "env.bin").write_bytes(b"e" * 65537)
    monkeypatch.setenv("SHADOW_MOVY_OFFLINE_WARM_MODE", "1")
    monkeypatch.setenv("SHADOW_HYDRATED_MASTER_SNAPSHOT_DIR", str(hydrated))
    monkeypatch.setenv("SHADOW_MASTER_ENV_SHM_DIR", str(shm))
    offline = shlex.split(orchestrator.get_harvested_onchain_args("aftermath"))
    assert "--histories" not in offline
    assert "--include-packages" in offline
    assert "--exclude-packages" in offline


def test_nonfuzz_exit74_yields_to_unattempted_worker(monkeypatch):
    monkeypatch.setattr(orchestrator, "_load_oneshot_state", lambda: {})
    orchestrator._WORKER_LAST_EXIT.clear()
    orchestrator._WORKER_RESTART_BACKOFF_UNTIL.clear()
    orchestrator._WORKER_RESTART_FAILURES.clear()
    orchestrator._WORKER_CRASH_RESTARTS.clear()
    orchestrator._WORKER_LAST_EXIT["sui_test"] = {"exit_code": 74}
    selected = orchestrator._rotate_non_fuzz_pool_items(
        {
            "sui_test": "movy sui test",
            "movy_static_analysis": "movy sui static-analysis",
            "analysis_call_graph": "movy analysis call-graph",
        },
        1,
        now_ts=1000.0,
    )
    assert selected[0][0] == "movy_static_analysis"


def _seed_args(tmp_path, dry_run=True):
    ipc = tmp_path / "ipc"
    runs = tmp_path / "runs"
    targets = tmp_path / "move_targets"
    data = tmp_path / "data"
    ipc.mkdir(exist_ok=True)
    (runs / "cetus_clmm" / "output_latest").mkdir(parents=True, exist_ok=True)
    (runs / "cetus_clmm" / "output_latest" / "env.bin").write_bytes(b"env")
    targets.mkdir(exist_ok=True)
    argv = [
        "--ipc-root", str(ipc),
        "--runs-root", str(runs),
        "--master-env", str(tmp_path / "master" / "env.bin"),
        "--shm-env", str(tmp_path / "shm" / "master_env.bin"),
        "--move-targets-root", str(targets),
        "--data-root", str(data),
        "--receipt", str(ipc / "parallax_9002_seed_receipt.json"),
        "--min-env-bytes", "1",
    ]
    if dry_run:
        argv.insert(0, "--dry-run")
    return argv


def test_seeder_dry_run_and_patched_control_readback(tmp_path, capsys):
    rc = seeder.main(_seed_args(tmp_path, dry_run=True))
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["dry_run"] is True
    assert report["mainnet_transaction_count"] == 0
    assert report["warmup"]["network_calls"] == 0
    assert report["receipt"]["written"] is False
    assert not (tmp_path / "master" / "env.bin").exists()
    assert not (tmp_path / "shm" / "master_env.bin").exists()

    args = seeder.build_parser().parse_args(_seed_args(tmp_path, dry_run=False))
    original = args.move_targets_root / "cetus_clmm"
    patched = args.data_root / "patched_controls" / "cetus_clmm" / "patched_src"
    original.mkdir(parents=True)
    patched.mkdir(parents=True)
    (original / "math.move").write_text(
        "module cetus::math { public fun checked(n: u64): u64 { n } }\n",
        encoding="utf-8",
    )
    (patched / "math.move").write_text(
        "module cetus::math { public fun checked(n: u64): u64 { n + 1 } }\n",
        encoding="utf-8",
    )
    controls, blockers, _skips = seeder.execute_patched_controls(args)
    assert not blockers
    cetus = controls["targets"]["cetus_clmm"]
    assert cetus["status"] == "staged_and_verified"
    assert cetus["distinct_from_unpatched"] is True
    manifest = json.loads(
        (args.data_root / "patched_controls" / "cetus_clmm" / "manifest.json").read_text()
    )
    assert manifest["distinct_from_unpatched"] is True
    assert manifest["original_package_digest"] != manifest["patched_package_digest"]



def test_checkpoint_unresolved_ids_skip_only_after_live_proof() -> None:
    unresolved = seeder.WARMUP_UNRESOLVED_OBJECT_IDS
    results = [
        {
            "object_id": seeder._normalize_object_id(raw),
            "status": "warmed" if seeder._normalize_object_id(raw) not in unresolved else "missing",
            "kinds": ["canonical_package"],
            "protocols": [],
            "historical": seeder._normalize_object_id(raw) in unresolved,
            "optional": seeder._normalize_object_id(raw) in unresolved,
        }
        for metadata in seeder.parallax.CANONICAL_17_PROTOCOL_REGISTRY.values()
        for raw in metadata.get("packages", ())
    ]
    pyth_ids = {
        seeder._normalize_object_id(raw)
        for key in ("packages", "shared_objects")
        for raw in seeder.parallax.CANONICAL_17_PROTOCOL_REGISTRY["pyth"].get(key, ())
    }
    pyth_ids.update(
        seeder._normalize_object_id(raw)
        for name, raw in seeder.parallax.default_onchain_probe_ids().items()
        if name.startswith("pyth_")
    )
    results.extend(
        {
            "object_id": object_id,
            "status": "warmed",
            "kinds": ["pyth_shared_object"],
            "protocols": ["pyth"],
        }
        for object_id in sorted(pyth_ids)
    )
    results.extend([
        {
            "object_id": object_id,
            "status": "missing",
            "kinds": ["hydration_catalog"],
            "protocols": [],
            "historical": True,
            "optional": True,
        }
        for object_id in sorted(unresolved)
        if object_id not in {
            "0x0688081e78440262a5841d707f99b88a7d01f933106f4e45689e3c6b963d48f6",
            "0x22ebd90555c6334525a1929f950f852777030037067169e5082a9b9566e2230f",
            "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
        }
    ])
    results.append({
        "object_id": "0x" + "f" * 64,
        "status": "missing",
        "kinds": ["hydration_catalog"],
        "protocols": [],
        "historical": False,
        "optional": False,
    })
    warmup = {
        "checkpoint": seeder.DEFAULT_CHECKPOINT,
        "status": "blocked",
        "missing_count": len(unresolved) + 1,
        "error_count": 0,
        "results": results,
    }
    master = {"status": "ok", "destinations": [{"verified": True}]}
    skips, blockers = seeder._reclassify_historical_not_at_checkpoint(warmup, master)
    assert len([item for item in skips if item.startswith("warmup_object_not_at_checkpoint:")]) == len(unresolved)
    assert blockers == ["warmup_objects_missing:1"]
    assert warmup["status"] == "blocked"

    results.pop()
    for item in results:
        if item["object_id"] in unresolved:
            item["status"] = "missing"
    warmup["missing_count"] = len(unresolved)
    skips, blockers = seeder._reclassify_historical_not_at_checkpoint(warmup, master)
    assert len(skips) == len(unresolved)
    assert blockers == []
    assert warmup["status"] == "ok"


def test_local_grpc_hydration_uses_movy_writer_and_verifies_readback(tmp_path):
    runs = tmp_path / "configured-runs"
    runs.mkdir()
    rpc_url = "http://127.0.0.1:9002"
    checkpoint = 341905794
    entries = [
        {
            "object_id": "0x" + "2" * 64,
            "version": 9,
            "digest": _sui_digest(2),
        },
        {
            "object_id": "0x" + "1" * 64,
            "version": 7,
            "digest": _sui_digest(1),
        },
    ]
    calls = []

    def writer_fixture(argv, timeout_seconds):
        calls.append((list(argv), timeout_seconds))
        assert "--graphql" not in argv
        assert "--graphql-deployment" in argv
        output = Path(argv[argv.index("-o") + 1])
        _write_local_hydration_receipt(
            output / "grpc_hydration_receipt.json",
            checkpoint=checkpoint,
            rpc_url=rpc_url,
            entries=entries,
        )
        return {"returncode": 0}

    result = seeder.run_local_grpc_hydration(
        runs_root=runs,
        rpc_endpoint=rpc_url,
        checkpoint=checkpoint,
        package_ids=[orchestrator.CETUS_CLMM_PACKAGE_ID],
        object_ids=[orchestrator.CANONICAL_ROOT_OBJECTS[0]],
        command_runner=writer_fixture,
    )
    assert result["status"] == "HYDRATED_SUCCESS"
    assert result["valid"] is True
    assert result["receipt"]["entry_count"] == 2
    # One primary object plus one linkage dependency is a valid Movy receipt.
    assert result["receipt"]["hydrated_count"] == 1
    assert result["mainnet_transaction_count"] == 0
    assert len(calls) == 1
    verdict = seeder.verify_local_grpc_hydration_receipt(
        runs / "ipc" / "output_latest" / "grpc_hydration_receipt.json",
        expected_checkpoint=checkpoint,
        expected_rpc_url=rpc_url,
    )
    assert verdict["valid"] is True


def test_local_grpc_hydration_rejects_dummy_digest_and_checkpoint_relabel(tmp_path):
    rpc_url = "http://127.0.0.1:9002"
    checkpoint = 341905794
    base_entry = {
        "object_id": "0x" + "3" * 64,
        "version": 7,
        "digest": _sui_digest(3),
    }
    for name, entry, written_checkpoint, expected_reason in (
        (
            "dummy-digest",
            {**base_entry, "digest": "synthetic-digest"},
            checkpoint,
            "invalid_sui_object_digest",
        ),
        ("relabeled", base_entry, checkpoint + 1, "checkpoint_mismatch"),
    ):
        runs = tmp_path / name
        runs.mkdir()

        def writer_fixture(argv, _timeout, *, entry=entry, written_checkpoint=written_checkpoint):
            output = Path(argv[argv.index("-o") + 1])
            _write_local_hydration_receipt(
                output / "grpc_hydration_receipt.json",
                checkpoint=written_checkpoint,
                rpc_url=rpc_url,
                entries=[entry],
            )
            return {"returncode": 0}

        result = seeder.run_local_grpc_hydration(
            runs_root=runs,
            rpc_endpoint=rpc_url,
            checkpoint=checkpoint,
            package_ids=[orchestrator.CETUS_CLMM_PACKAGE_ID],
            object_ids=[orchestrator.CANONICAL_ROOT_OBJECTS[0]],
            command_runner=writer_fixture,
        )
        assert result["status"] == "HYDRATION_RECEIPT_INVALID"
        assert result["valid"] is False
        assert expected_reason in result["error"]


def test_local_grpc_hydration_failures_never_fabricate_success(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    result = seeder.run_local_grpc_hydration(
        runs_root=runs,
        rpc_endpoint="http://127.0.0.1:9002",
        checkpoint=341905794,
        package_ids=[orchestrator.CETUS_CLMM_PACKAGE_ID],
        object_ids=[orchestrator.CANONICAL_ROOT_OBJECTS[0]],
        command_runner=lambda _argv, _timeout: {"returncode": 1},
    )
    assert result["status"] == "HYDRATION_FAILED"
    assert result["valid"] is False
    assert not (runs / "ipc" / "output_latest" / "grpc_hydration_receipt.json").exists()
    with pytest.raises(ValueError, match="non-local PARALLAX"):
        seeder.build_local_grpc_hydration_command(
            output_dir=runs / "ipc" / "output_latest",
            rpc_endpoint="https://fullnode.mainnet.sui.io:443",
            checkpoint=341905794,
            package_ids=[orchestrator.CETUS_CLMM_PACKAGE_ID],
            object_ids=[orchestrator.CANONICAL_ROOT_OBJECTS[0]],
        )


def test_local_grpc_hydration_uses_movy_long_checkpoint_flag(tmp_path):
    command = seeder.build_local_grpc_hydration_command(
        output_dir=tmp_path / "output_latest",
        rpc_endpoint="http://127.0.0.1:9002",
        checkpoint=341905794,
        package_ids=[orchestrator.CETUS_CLMM_PACKAGE_ID],
        object_ids=[orchestrator.CANONICAL_ROOT_OBJECTS[0]],
    )
    assert "-c" not in command
    checkpoint_index = command.index("--checkpoint")
    assert command[checkpoint_index + 1] == "341905794"
