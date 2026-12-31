"""ERSIN5-VM1-LEONTIEF-UNIT: canonical systemd unit contract for the Leontief UCB loop.

Offline contract tests (E1): parse scripts/monitoring/systemd/
shadow-leontief-ucb-loop.service and assert the live VM2 readback contract
(caller, paths, environment, lifecycle + safety) so VM1 can run the identical
loop, plus a guard that the bootstrap script cannot overwrite the unit with
the legacy variant again. Nothing is installed, started or deployed here; no
VM, database or graph store is touched (F-27/F-28). e2=0, e3=0,
full_loop_accepted=false.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIT_REL = Path("scripts/monitoring/systemd/shadow-leontief-ucb-loop.service")
UNIT_PATH = ROOT / UNIT_REL
LOOP_SCRIPT_REL = Path("scripts/leontief_ucb_loop.py")
LOOP_SCRIPT_PATH = ROOT / LOOP_SCRIPT_REL
BOOTSTRAP_REL = Path("scripts/ops/bootstrap_azure_vm_observability_and_openclaw_node.sh")
BOOTSTRAP_PATH = ROOT / BOOTSTRAP_REL

PROD = "/srv/shadow/prod"
REPO = f"{PROD}/repo"
VENV_PYTHON = "/srv/shadow/venvs/shadow/bin/python3"
EXEC_START = f"{VENV_PYTHON} {REPO}/scripts/leontief_ucb_loop.py"
ENVIRONMENT_FILE = f"-{PROD}/shadow-env"
EXPECTED_ENVIRONMENT = {
    "SHADOW_DATA_ROOT": PROD,
    "SHADOW_IPC_DIR": f"{PROD}/ipc",
    "SHADOW_MEMORY_DIR": f"{PROD}/data/memory",
    "PYTHONPATH": f"{REPO}/src:{REPO}",
}
ALLOWED_UNIT_DIRECTIVES = {"Description", "Documentation", "After", "Wants"}
ALLOWED_SERVICE_DIRECTIVES = {
    "Type",
    "User",
    "Group",
    "EnvironmentFile",
    "Environment",
    "WorkingDirectory",
    "ExecStart",
    "Restart",
    "RestartSec",
    "MemoryMax",
    "Nice",
}
FORBIDDEN_ROLE_TOKENS = ("movy", "parallax", "9002", "9005", "9006")
SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(?:token|password|passwd|secret|api[_-]?key|bearer"
    r"|authorization|credential)s?\s*="
)
SECRET_LITERALS = (
    re.compile(r"\b(?:ghp|gho|ghr|github_pat)_[A-Za-z0-9_]{8,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{12,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"https?://[^\s/:]+:[^\s/@]+@"),
)


def _parse_unit_text(text: str, source: str) -> dict[str, list[tuple[str, str]]]:
    """Minimal systemd-unit parse: section name -> ordered (key, value) directives."""
    sections: dict[str, list[tuple[str, str]]] = {}
    current: list[tuple[str, str]] | None = None
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1].strip(), [])
            continue
        key, sep, value = line.partition("=")
        assert sep, f"{source}:{line_no}: directive without '=': {raw!r}"
        assert current is not None, f"{source}:{line_no}: directive outside a section: {raw!r}"
        current.append((key.strip(), value.strip()))
    return sections


def _unit_sections() -> dict[str, list[tuple[str, str]]]:
    assert UNIT_PATH.is_file(), f"missing canonical unit file: {UNIT_REL}"
    return _parse_unit_text(UNIT_PATH.read_text(encoding="utf-8"), str(UNIT_REL))


def _service_directives() -> dict[str, list[str]]:
    sections = _unit_sections()
    assert "Service" in sections, f"{UNIT_REL}: missing [Service] section"
    service: dict[str, list[str]] = {}
    for key, value in sections["Service"]:
        service.setdefault(key, []).append(value)
    return service


def _bootstrap_leontief_heredoc() -> list[str]:
    """Lines of the shadow-leontief-ucb-loop.service heredoc written by the bootstrap."""
    assert BOOTSTRAP_PATH.is_file(), f"missing bootstrap script: {BOOTSTRAP_REL}"
    lines = BOOTSTRAP_PATH.read_text(encoding="utf-8").splitlines()
    starts = [
        i
        for i, line in enumerate(lines)
        if "shadow-leontief-ucb-loop.service" in line and "tee" in line
    ]
    assert len(starts) == 1, (
        f"{BOOTSTRAP_REL}: expected exactly one leontief unit writer, found {len(starts)}"
    )
    body: list[str] = []
    terminated = False
    for line in lines[starts[0] + 1 :]:
        if line.strip() == "EOF":
            terminated = True
            break
        body.append(line)
    assert terminated, f"{BOOTSTRAP_REL}: unterminated leontief unit heredoc"
    return body


# ---------------------------------------------------------------------------
# canonical unit file: existence, sections, caller, paths, environment
# ---------------------------------------------------------------------------


def test_canonical_unit_file_exists_in_repo() -> None:
    assert UNIT_PATH.is_file(), f"missing canonical unit: {UNIT_REL}"
    assert UNIT_PATH.stat().st_size > 0


def test_unit_has_canonical_sections_and_install_target() -> None:
    sections = _unit_sections()
    assert set(sections) == {"Unit", "Service", "Install"}
    assert dict(sections["Install"]) == {"WantedBy": "multi-user.target"}
    unit_keys = {key for key, _ in sections["Unit"]}
    assert unit_keys <= ALLOWED_UNIT_DIRECTIVES
    assert "Description" in unit_keys


def test_exec_start_matches_live_vm2_contract() -> None:
    service = _service_directives()
    assert service.get("ExecStart") == [EXEC_START]
    argv = service["ExecStart"][0].split()
    assert argv[0] == VENV_PYTHON  # dedicated shadow venv interpreter, not system python
    assert argv[1:] == [f"{REPO}/scripts/leontief_ucb_loop.py"]  # single caller, no arguments


def test_environment_file_is_the_optional_prod_file() -> None:
    service = _service_directives()
    assert service.get("EnvironmentFile") == [ENVIRONMENT_FILE]
    value = service["EnvironmentFile"][0]
    assert value.startswith("-")  # '-' prefix: a missing env file never blocks boot
    assert value[1:] == f"{PROD}/shadow-env"


def test_environment_matches_live_vm2_contract_exactly() -> None:
    service = _service_directives()
    env: dict[str, str] = {}
    for value in service.get("Environment", []):
        key, sep, raw = value.partition("=")
        assert sep, f"{UNIT_REL}: malformed Environment directive: {value!r}"
        assert key not in env, f"{UNIT_REL}: duplicate Environment key: {key}"
        env[key] = raw
    assert env == EXPECTED_ENVIRONMENT


def test_paths_are_consistent_and_map_into_this_checkout() -> None:
    service = _service_directives()
    assert service.get("WorkingDirectory") == [REPO]
    # single-SSD prod layout (PKG163): ipc and memory live under the prod root
    assert EXPECTED_ENVIRONMENT["SHADOW_IPC_DIR"] == f"{PROD}/ipc"
    assert EXPECTED_ENVIRONMENT["SHADOW_MEMORY_DIR"] == f"{PROD}/data/memory"
    # every PYTHONPATH entry maps to an existing directory in this checkout
    for entry in EXPECTED_ENVIRONMENT["PYTHONPATH"].split(":"):
        assert entry == REPO or entry.startswith(f"{REPO}/")
        if entry == REPO:
            assert ROOT.is_dir(), f"PYTHONPATH entry missing in checkout: {entry}"
        else:
            target = ROOT / entry[len(REPO) + 1 :]
            assert target.is_dir(), f"PYTHONPATH entry missing in checkout: {entry}"
    # the ExecStart caller maps to the repo file
    assert (ROOT / "scripts" / "leontief_ucb_loop.py").is_file()


def test_referenced_loop_script_is_the_measured_input_producer() -> None:
    assert LOOP_SCRIPT_PATH.is_file(), f"missing caller script: {LOOP_SCRIPT_REL}"
    body = LOOP_SCRIPT_PATH.read_text(encoding="utf-8")
    # measured-input producer + canonical dual-graph rehydration (PKG165-T5)
    assert "publish_unified_math_measured_inputs" in body
    assert "rehydrate_canonical_dual_graph_if_missing" in body
    # consumes the environment the unit exports
    assert 'os.environ.get("SHADOW_IPC_DIR"' in body
    assert 'os.environ.get("SHADOW_MEMORY_DIR"' in body
    assert "def main() -> int:" in body


# ---------------------------------------------------------------------------
# safety properties: lifecycle, resources, single role, no secrets
# ---------------------------------------------------------------------------


def test_restart_and_resource_limits_match_live_vm2_contract() -> None:
    service = _service_directives()
    assert service.get("Restart") == ["always"]
    assert service.get("RestartSec") == ["15s"]
    assert service.get("MemoryMax") == ["6G"]
    assert service.get("Nice") == ["5"]


def test_service_directives_stay_within_the_canonical_allowlist() -> None:
    service = _service_directives()
    unexpected = set(service) - ALLOWED_SERVICE_DIRECTIVES
    assert not unexpected, f"{UNIT_REL}: non-canonical Service directives: {sorted(unexpected)}"
    # no process hooks around the single caller (no role mixing via Exec* lines)
    for forbidden in ("ExecStartPre", "ExecStartPost", "ExecStop", "ExecReload", "ExecCondition"):
        assert forbidden not in service
    # dedicated non-root service account, long-running simple service
    assert service.get("Type") == ["simple"]
    assert service.get("User") == ["azureuser"]
    assert service.get("Group") == ["azureuser"]


def test_no_movy_or_parallax_role_mixing() -> None:
    text = UNIT_PATH.read_text(encoding="utf-8").lower()
    for token in FORBIDDEN_ROLE_TOKENS:
        assert token not in text, f"{UNIT_REL}: role-mixing token {token!r} in unit"
    service = _service_directives()
    assert service["ExecStart"][0].endswith("/scripts/leontief_ucb_loop.py")


def test_no_hardcoded_secrets() -> None:
    text = UNIT_PATH.read_text(encoding="utf-8")
    assignment = SECRET_ASSIGNMENT.search(text)
    assert assignment is None, (
        f"{UNIT_REL}: credential-style assignment {assignment and assignment.group(0)!r}"
    )
    for pattern in SECRET_LITERALS:
        literal = pattern.search(text)
        assert literal is None, (
            f"{UNIT_REL}: hardcoded secret literal {literal and literal.group(0)!r}"
        )


# ---------------------------------------------------------------------------
# bootstrap overwrite guard: a re-run must write the same canonical unit
# ---------------------------------------------------------------------------


def test_bootstrap_writes_exactly_the_canonical_leontief_unit() -> None:
    heredoc = _bootstrap_leontief_heredoc()
    heredoc_text = "\n".join(heredoc)
    # unquoted heredoc: shell variables would make the deployed unit non-reproducible
    assert "${" not in heredoc_text, f"{BOOTSTRAP_REL}: heredoc contains shell variables"
    assert "$(" not in heredoc_text, f"{BOOTSTRAP_REL}: heredoc contains command substitution"
    unit_text = UNIT_PATH.read_text(encoding="utf-8")
    canonical_lines = [line.rstrip() for line in unit_text.splitlines() if line.strip()]
    heredoc_lines = [line.rstrip() for line in heredoc if line.strip()]
    assert heredoc_lines == canonical_lines, (
        f"{BOOTSTRAP_REL}: leontief unit heredoc deviates from {UNIT_REL}"
    )
