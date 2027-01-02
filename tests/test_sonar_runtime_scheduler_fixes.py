"""Regression tests for SONAR-RUNTIME-SCHEDULER-FIXES.

All runtime paths are isolated per test. Imports and publication never touch
production IPC, databases, graphs, or solver services.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from src.sui_audit_workflow import scheduler
from src.sui_audit_workflow.grounded_smt_queue_producer import publish_grounded_smt2

ROOT = Path(__file__).resolve().parents[1]
_RUNTIME_ENV_KEYS = (
    "SHADOW_DATA_ROOT",
    "SHADOW_BASE_DIR",
    "SHADOW_RUNTIME_DIR",
    "SHADOW_GROUNDED_SMT_QUEUE",
    "SHADOW_SMT_RACER_PEER_QUEUE",
)


def _isolated_runtime_constants(tmp_path: Path, overrides: dict[str, str] | None = None) -> dict[str, str]:
    """Import both modules in a fresh process so env defaults are really exercised."""
    env = os.environ.copy()
    for key in _RUNTIME_ENV_KEYS:
        env.pop(key, None)
    env["SHADOW_DATA_ROOT"] = str(tmp_path)
    if overrides:
        env.update(overrides)
    code = (
        "import json; "
        "from scripts import real_dual_solver_smt_racer as racer; "
        "from src.sui_audit_workflow import grounded_smt_queue_producer as producer; "
        "print(json.dumps({"
        "'racer_queue': racer.GROUNDED_SMT_QUEUE_DIR, "
        "'peer_queue': racer.PEER_PULL_QUEUE, "
        "'producer_queue': producer.DEFAULT_QUEUE_DIR"
        "}))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _installed_producer_checkout_racer_constants(
    tmp_path: Path, overrides: dict[str, str] | None = None
) -> dict[str, str]:
    """Fault-inject distinct installed/checkout module roots in a fresh process."""
    site_packages = tmp_path / "site-packages"
    installed_package = site_packages / "sui_audit_workflow"
    installed_package.mkdir(parents=True)
    (installed_package / "__init__.py").write_text("", encoding="utf-8")
    for filename in ("azure_paths.py", "grounded_smt_queue_producer.py"):
        shutil.copy2(ROOT / "src" / "sui_audit_workflow" / filename, installed_package / filename)

    env = os.environ.copy()
    for key in _RUNTIME_ENV_KEYS:
        env.pop(key, None)
    if overrides:
        env.update(overrides)
    code = (
        "import importlib.util, json, sys; "
        "from pathlib import Path; "
        "sys.path.insert(0, sys.argv[1]); "
        "from sui_audit_workflow import azure_paths; "
        "azure_paths.AZURE_DATA_ROOT = str(Path(sys.argv[1]) / 'missing-prod-root'); "
        "from sui_audit_workflow import grounded_smt_queue_producer as producer; "
        "racer_path = Path(sys.argv[2]) / 'scripts' / 'real_dual_solver_smt_racer.py'; "
        "spec = importlib.util.spec_from_file_location('checkout_racer', racer_path); "
        "racer = importlib.util.module_from_spec(spec); "
        "spec.loader.exec_module(racer); "
        "print(json.dumps({"
        "'racer_queue': racer.GROUNDED_SMT_QUEUE_DIR, "
        "'peer_queue': racer.PEER_PULL_QUEUE, "
        "'producer_queue': producer.DEFAULT_QUEUE_DIR, "
        "'racer_file': racer.__file__, "
        "'producer_file': producer.__file__"
        "}))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, str(site_packages), str(ROOT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_installed_producer_and_checkout_racer_share_fixed_default_without_env(
    tmp_path: Path,
) -> None:
    values = _installed_producer_checkout_racer_constants(tmp_path)
    expected = "/srv/shadow/prod/runtime/grounded_smt_queue"
    assert values["racer_queue"] == values["peer_queue"] == values["producer_queue"] == expected
    assert Path(values["producer_file"]).is_relative_to(tmp_path / "site-packages")
    assert Path(values["racer_file"]).resolve() == (
        ROOT / "scripts" / "real_dual_solver_smt_racer.py"
    ).resolve()


@pytest.mark.parametrize("root_key", ("SHADOW_DATA_ROOT", "SHADOW_BASE_DIR"))
def test_installed_producer_and_checkout_racer_honor_data_root_overrides(
    tmp_path: Path, root_key: str
) -> None:
    data_root = tmp_path / "explicit-data-root"
    data_root.mkdir()
    values = _installed_producer_checkout_racer_constants(tmp_path, {root_key: str(data_root)})
    expected = str(data_root / "runtime" / "grounded_smt_queue")
    assert values["racer_queue"] == values["peer_queue"] == values["producer_queue"] == expected


def test_installed_producer_and_checkout_racer_honor_runtime_override(tmp_path: Path) -> None:
    runtime = tmp_path / "explicit-runtime"
    values = _installed_producer_checkout_racer_constants(
        tmp_path, {"SHADOW_RUNTIME_DIR": str(runtime)}
    )
    expected = str(runtime / "grounded_smt_queue")
    assert values["racer_queue"] == values["peer_queue"] == values["producer_queue"] == expected


def test_installed_producer_and_checkout_racer_honor_queue_overrides(tmp_path: Path) -> None:
    local_queue = tmp_path / "explicit-local-queue"
    peer_queue = tmp_path / "explicit-peer-queue"
    values = _installed_producer_checkout_racer_constants(
        tmp_path,
        {
            "SHADOW_GROUNDED_SMT_QUEUE": str(local_queue),
            "SHADOW_SMT_RACER_PEER_QUEUE": str(peer_queue),
        },
    )
    assert values["racer_queue"] == values["producer_queue"] == str(local_queue)
    assert values["peer_queue"] == str(peer_queue)


def test_grounded_queue_data_root_override_uses_private_per_run_runtime(tmp_path: Path) -> None:
    values = _isolated_runtime_constants(tmp_path)
    expected = tmp_path / "runtime" / "grounded_smt_queue"
    assert values == {
        "racer_queue": str(expected),
        "peer_queue": str(expected),
        "producer_queue": str(expected),
    }
    for value in values.values():
        assert Path(value).is_relative_to(tmp_path)
        assert not value.startswith(("/dev/shm/", "/var/tmp/"))
        assert value not in ("/tmp", "/dev/shm", "/var/tmp")


def test_explicit_runtime_and_queue_overrides_are_preserved(tmp_path: Path) -> None:
    runtime = tmp_path / "explicit-runtime"
    local_queue = tmp_path / "explicit-local-queue"
    peer_queue = tmp_path / "explicit-peer-queue"
    producer_queue = tmp_path / "explicit-producer-queue"
    racer_values = _isolated_runtime_constants(
        tmp_path,
        {
            "SHADOW_RUNTIME_DIR": str(runtime),
            "SHADOW_GROUNDED_SMT_QUEUE": str(local_queue),
            "SHADOW_SMT_RACER_PEER_QUEUE": str(peer_queue),
        },
    )
    assert racer_values["racer_queue"] == str(local_queue)
    assert racer_values["peer_queue"] == str(peer_queue)
    assert racer_values["producer_queue"] == str(local_queue)

    runtime_default = _isolated_runtime_constants(tmp_path, {"SHADOW_RUNTIME_DIR": str(runtime)})
    expected = runtime / "grounded_smt_queue"
    assert runtime_default == {
        "racer_queue": str(expected),
        "peer_queue": str(expected),
        "producer_queue": str(expected),
    }

    producer_override = _isolated_runtime_constants(
        tmp_path, {"SHADOW_GROUNDED_SMT_QUEUE": str(producer_queue)}
    )
    assert producer_override["producer_queue"] == str(producer_queue)


def test_grounded_producer_creates_private_override_and_rejects_ungrounded(tmp_path: Path) -> None:
    queue = tmp_path / "private-runtime" / "grounded_smt_queue"
    theorem = (
        ";; [BYTECODE_GROUNDED_SMT2] target=test module=test function=grounded\n"
        "(set-logic QF_BV)\n(check-sat)\n"
    )
    published = publish_grounded_smt2(theorem, queue_dir=queue, filename_stem="grounded")
    assert published["status"] == "PUBLISHED"
    assert Path(published["path"]) == queue / "grounded.smt2"
    if os.name != "nt":
        assert stat.S_IMODE(queue.stat().st_mode) & 0o077 == 0
    with pytest.raises(ValueError, match="refusing_to_publish_ungrounded_theorem"):
        publish_grounded_smt2("(set-logic QF_BV)\n(check-sat)\n", queue_dir=queue)


@pytest.mark.skipif(not scheduler._PYDANTIC_CONTRACT_AVAILABLE, reason="Pydantic contract is optional")
@pytest.mark.parametrize(
    ("contract_name", "expected_message"),
    [
        ("LinucbStateContract", "LinUCB state contract drifted from LINUCB_STATE_FIELDS"),
        ("LinucbArmContract", "LinUCB arm contract drifted from LINUCB_ARM_FIELDS"),
        ("LinucbLedgerEntryContract", "LinUCB ledger contract drifted from LINUCB_LEDGER_FIELDS"),
    ],
)
def test_scheduler_contract_guard_rejects_each_field_drift(
    monkeypatch: pytest.MonkeyPatch, contract_name: str, expected_message: str
) -> None:
    contract = getattr(scheduler, contract_name)
    monkeypatch.setattr(contract, "model_fields", {})
    with pytest.raises(RuntimeError, match=expected_message):
        scheduler._linucb_contract_field_guard()
