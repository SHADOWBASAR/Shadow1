"""PKG-157 real single-writer control-channel regression tests.

Every database is an isolated tmp_path SQLite WAL database. The tests execute
actual bridge code and SQL, never a mock writer, service, network or project DB.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402


def _control_payload(*, updated_at_ms: int = 1_000) -> dict[str, Any]:
    return {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "navi_prime",
        "package_digest": "0xreal-package",
        "checkpoint": 341_905_794,
        "privilege_functions": ["pool::liquidate", "pool::swap"],
        "include_modules": ["pool"],
        "include_functions": ["pool::liquidate", "pool::swap"],
        "pyth_feed_status": "VERIFIED_149B",
        "pyth_feed_ids": ["real-feed-id"],
        "pyth_freshness_epoch_ms": 149,
        "pyth_feed_telemetry": {
            "status": "VERIFIED_149B",
            "freshness_epoch_ms": 149,
            "vaa_verified": True,
        },
        "mutation_policy_bcs_hex": "0102ff",
        "updated_at_ms": updated_at_ms,
    }


def _write_control(ipc_dir: Path, payload: dict[str, Any]) -> Path:
    ipc_dir.mkdir(parents=True, exist_ok=True)
    path = ipc_dir / "movy_control_navi_prime.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _insert_observation(
    bus_path: Path,
    *,
    run_id: str,
    reward_class: str,
    observed_delta: float,
    observed_at_ms: int,
    source_sha256: str = "ab" * 32,
) -> None:
    con = sqlite3.connect(str(bus_path), timeout=2.0)
    try:
        con.execute(
            """INSERT INTO ipc_framework_observations (
                run_id, framework_id, target_slug, module_fn, defect_class,
                reward_class, observed_delta, source_sha256, observed_at_ms
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                run_id,
                "Movy_Fuzzer",
                "navi_prime",
                "pool::swap",
                "DT_0001_ORACLE",
                reward_class,
                observed_delta,
                source_sha256,
                observed_at_ms,
            ),
        )
        con.commit()
    finally:
        con.close()


def _control_row(bus_path: Path) -> tuple[Any, ...]:
    uri = bus_path.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        return con.execute(
            """SELECT checkpoint, package_digest, privilege_fns_csv,
                      include_modules_csv, include_functions_csv, pyth_status,
                      pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                      mutation_policy_bcs, updated_at_ms
               FROM ipc_movy_control WHERE target_name='navi_prime'"""
        ).fetchone()
    finally:
        con.close()


def test_real_writer_reader_effect_chain_and_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ipc_dir = tmp_path / "ipc"
    source = _write_control(ipc_dir, _control_payload())
    original_source = source.read_bytes()
    bus_path = ipc_dir / bridge.BUS_FILENAME

    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "PUBLISHED"
    assert first["control_rows_written"] == 1
    assert first["observations_read"] == 0
    assert first["e2_evidence"] == "UNCHECKED"
    assert first["e3_count"] == 0
    assert first["full_loop_accepted"] is False
    row = _control_row(bus_path)
    assert row[0] == 341_905_794
    assert row[2] == "pool::liquidate,pool::swap"
    assert row[5:9] == ("VERIFIED_149B", 149, 1, 1)
    assert row[9] == b"\x01\x02\xff"

    # This is a schema-valid Rust-writer fixture in the isolated DB. The
    # production INSERT itself is executed by the Rust roundtrip unit test.
    _insert_observation(
        bus_path,
        run_id="rust-coverage-1",
        reward_class="CLASS2_COVERAGE",
        observed_delta=0.25,
        observed_at_ms=2_000,
    )
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    positive = json.loads(capsys.readouterr().out)
    assert positive["status"] == "EFFECT_APPLIED"
    assert positive["observations_read"] == 1
    assert positive["controls_reordered"] == 1
    assert positive["control_rows_written"] == 0
    row = _control_row(bus_path)
    assert row[2] == "pool::swap,pool::liquidate"
    assert row[4] == "pool::swap,pool::liquidate"
    # PKG161-CODERABBIT-TRIAGE (source generation): the feedback reorder
    # persists ONLY the selector columns; updated_at_ms stays the SOURCE
    # generation timestamp (1_000) instead of being bumped to the
    # observation time -- bumping it made later genuinely newer source
    # generations fail the upsert guard.
    assert row[10] == 1_000
    assert source.read_bytes() == original_source

    _insert_observation(
        bus_path,
        run_id="rust-refuted-2",
        reward_class="CLASS3_REFUTED",
        observed_delta=0.50,
        observed_at_ms=3_000,
    )
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    negative = json.loads(capsys.readouterr().out)
    assert negative["status"] == "EFFECT_APPLIED"
    assert negative["observations_read"] == 2
    assert negative["e3_count"] == 0
    assert negative["full_loop_accepted"] is False
    row = _control_row(bus_path)
    assert row[2] == "pool::liquidate,pool::swap"
    assert row[4] == "pool::liquidate,pool::swap"
    # source generation stays untouched by the feedback reorder (see above)
    assert row[10] == 1_000
    con = sqlite3.connect(str(bus_path))
    try:
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        con.close()


def test_stale_and_invalid_control_cannot_overwrite_or_reset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ipc_dir = tmp_path / "ipc"
    _write_control(ipc_dir, _control_payload(updated_at_ms=2_000))
    bus_path = ipc_dir / bridge.BUS_FILENAME
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    capsys.readouterr()
    baseline = _control_row(bus_path)
    con = sqlite3.connect(str(bus_path))
    try:
        con.execute("CREATE TABLE pkg157_sentinel (value TEXT NOT NULL) STRICT")
        con.execute("INSERT INTO pkg157_sentinel VALUES ('preserve')")
        con.commit()
    finally:
        con.close()

    stale = _control_payload(updated_at_ms=1_000)
    stale["checkpoint"] = 339_738_000
    stale["privilege_functions"] = ["pool::stale"]
    _write_control(ipc_dir, stale)
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    stale_result = json.loads(capsys.readouterr().out)
    assert stale_result["control_rows_written"] == 0
    assert _control_row(bus_path) == baseline

    invalid = _control_payload(updated_at_ms=3_000)
    invalid["checkpoint"] = 0
    _write_control(ipc_dir, invalid)
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 1
    error = json.loads(capsys.readouterr().out)
    assert error["status"] == "ERROR"
    assert error["error_type"] == "ValueError"
    assert error["e3_count"] == 0
    assert error["full_loop_accepted"] is False
    assert _control_row(bus_path) == baseline
    con = sqlite3.connect(str(bus_path))
    try:
        assert con.execute("SELECT value FROM pkg157_sentinel").fetchone() == ("preserve",)
    finally:
        con.close()


def test_second_python_writer_is_rejected_without_touching_db(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ipc_dir = tmp_path / "ipc"
    _write_control(ipc_dir, _control_payload())
    lock_path = ipc_dir / bridge.LOCK_FILENAME
    bus_path = ipc_dir / bridge.BUS_FILENAME
    with bridge._writer_lock(lock_path):
        assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 75
        busy = json.loads(capsys.readouterr().out)
        assert busy["status"] == "WRITER_LOCK_BUSY"
        assert busy["full_loop_accepted"] is False
        assert not bus_path.exists()
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    assert json.loads(capsys.readouterr().out)["control_rows_written"] == 1


def test_hermes_verified_vaa_is_normalized_to_verified_149b(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ipc_dir = tmp_path / "ipc"
    payload = _control_payload()
    payload["pyth_feed_status"] = "HERMES_VERIFIED_VAA"
    _write_control(ipc_dir, payload)
    bus_path = ipc_dir / bridge.BUS_FILENAME
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "PUBLISHED"
    row = _control_row(bus_path)
    assert row[5] == "VERIFIED_149B"


def test_feed_id_object_is_normalized_to_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ipc_dir = tmp_path / "ipc"
    payload = _control_payload()
    payload["pyth_feed_ids"] = {"BTC_USD": "0xfeed"}
    _write_control(ipc_dir, payload)
    bus_path = ipc_dir / bridge.BUS_FILENAME
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "PUBLISHED"
    row = _control_row(bus_path)
    assert row[8] == 1


def test_observation_reader_rejects_non_hex_source_identity(tmp_path: Path) -> None:
    ipc_dir = tmp_path / "ipc"
    result = bridge.run_once(ipc_dir)
    assert result["status"] == "IDLE"
    bus_path = ipc_dir / bridge.BUS_FILENAME
    _insert_observation(
        bus_path,
        run_id="invalid-source",
        reward_class="ERROR",
        observed_delta=0.0,
        observed_at_ms=1_000,
        source_sha256="g" * 64,
    )
    with pytest.raises(ValueError, match="invalid framework observation"):
        bridge.read_framework_observations(bus_path)


def test_real_python_cli_process_returns_json_and_zero(tmp_path: Path) -> None:
    ipc_dir = tmp_path / "ipc"
    _write_control(ipc_dir, _control_payload())
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "ops" / "shadow_control_channel_bridge.py"),
            "--ipc-dir",
            str(ipc_dir),
            "--once",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    receipt = json.loads(completed.stdout)
    assert receipt["status"] == "PUBLISHED"
    assert receipt["control_rows_written"] == 1
    assert receipt["database_resets"] == 0
    assert receipt["e3_count"] == 0
    assert receipt["full_loop_accepted"] is False
