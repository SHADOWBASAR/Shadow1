"""PKG163 Track 5 security and CI regressions; offline and read-only."""

from __future__ import annotations

import ast
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
from types import SimpleNamespace

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _function_node(relative: str, function_name: str) -> ast.FunctionDef:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
    return next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name
    )


def _forbidden_output(name: str) -> Path:
    return Path.cwd().resolve().parent / f"pkg163-forbidden-{os.getpid()}" / name


def test_movy_build_root_falls_back_to_private_temp_0700(monkeypatch):
    relative = "scripts/movy_dual_solver_sync_orchestrator.py"
    source = (ROOT / relative).read_text(encoding="utf-8")
    node = _function_node(relative, "_resolve_movy_build_root")
    namespace = {"os": os, "Path": Path, "tempfile": __import__("tempfile")}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / relative), "exec"), namespace)
    original_is_dir = Path.is_dir

    def no_prod_root(path: Path) -> bool:
        if path == Path("/srv/shadow/prod"):
            return False
        return original_is_dir(path)

    monkeypatch.setattr(Path, "is_dir", no_prod_root)
    root = Path(namespace["_resolve_movy_build_root"]())
    try:
        assert root.parent == Path(__import__("tempfile").gettempdir())
        assert root.name.startswith("shadow_movy_builds_")
        if os.name != "nt":
            assert stat.S_IMODE(root.stat().st_mode) == 0o700
    finally:
        root.rmdir()
    function_source = ast.get_source_segment(source, node) or ""
    assert 'Path("/srv/shadow/prod")' in function_source
    assert 'Path("/dev/shm/movy_builds")' not in function_source
    assert "os.chmod(root, 0o700)" in function_source
    assert 'os.path.exists("/dev/shm")' not in source
    assert 'os.statvfs("/dev/shm")' not in source
    assert 'os.path.isdir("/dev/shm")' not in source
    assert "os.chmod(eff_shm_shadow, 0o700)" in source


def test_cvlm_atomic_output_allows_temp_and_rejects_traversal(tmp_path):
    module = _load_module("pkg163_cvlm", "scripts/cvlm_honest_wrapper.py")
    allowed = tmp_path / "allowed.json"
    legacy_tmp = allowed.with_name(f"{allowed.name}.tmp.{os.getpid()}")
    legacy_tmp.write_text("sentinel", encoding="utf-8")
    module._atomic_write_json(allowed, {"ok": True})
    assert json.loads(allowed.read_text(encoding="utf-8")) == {"ok": True}
    assert legacy_tmp.read_text(encoding="utf-8") == "sentinel"
    forbidden = _forbidden_output("cvlm.json")
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module._atomic_write_json(forbidden, {"ok": False})
    assert not forbidden.exists()


def test_cvlm_invalid_output_is_rejected_before_prover(monkeypatch, tmp_path):
    module = _load_module("pkg163_cvlm_early", "scripts/cvlm_honest_wrapper.py")
    package = tmp_path / "package"
    package.mkdir()

    def unexpected_prover_lookup():
        raise AssertionError("prover lookup happened before output validation")

    monkeypatch.setattr(module, "find_real_certora_prover", unexpected_prover_lookup)
    args = SimpleNamespace(package=str(package), output_json=str(_forbidden_output("early.json")), cvlm_root=None, rule=None)
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module.run_verify(args)


def test_knowdit_cli_output_is_validated_before_any_write(tmp_path):
    module = _load_module("pkg163_knowdit", "scripts/knowdit_rex_ityfuzz_graph_engine.py")
    allowed = tmp_path / "allowed.json"
    assert module._resolve_cli_output_path(allowed) == allowed.resolve()
    legacy_tmp = allowed.with_name(f"{allowed.name}.tmp.{os.getpid()}")
    legacy_tmp.write_text("sentinel", encoding="utf-8")
    module._atomic_write_json(allowed, {"ok": True})
    assert json.loads(allowed.read_text(encoding="utf-8")) == {"ok": True}
    assert legacy_tmp.read_text(encoding="utf-8") == "sentinel"
    forbidden = _forbidden_output("knowdit.json")
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module._atomic_write_json(forbidden, {"ok": False})
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module.main(
            [
                "--package",
                str(tmp_path / "missing-package"),
                "--output-json",
                str(forbidden),
                "--no-neo4j",
            ]
        )
    assert not forbidden.exists()


@pytest.mark.parametrize(
    "value",
    [
        "HEAD",
        "main",
        "refs/heads/main",
        "abc123",
        "HEAD~1",
        "deadbeef^",
        "HEAD@{1}",
        "main@{upstream}",
        "_release",
        "refs/heads/_release",
        "_pkg165_t7_baseline",
    ],
)
def test_release_commitish_allowlist_accepts_normal_revisions(value):
    module = _load_module("pkg163_release", "scripts/release/build_release_manifest.py")
    assert module.safe_commitish(value) == value


@pytest.mark.parametrize(
    "value",
    [None, "", "-HEAD", "-_release", "--upload-pack=anything", "HEAD;anything", "HEAD anything", "../HEAD", "HEAD:path", "_release;anything"],
)
def test_release_commitish_allowlist_rejects_argument_injection(value):
    module = _load_module("pkg163_release_injection", "scripts/release/build_release_manifest.py")
    with pytest.raises(ValueError, match="unsafe base commit-ish"):
        module.safe_commitish(value)


def test_release_invalid_commitish_never_reaches_revision_command(monkeypatch):
    module = _load_module("pkg163_release_no_git", "scripts/release/build_release_manifest.py")
    calls = []

    def fake_git(root, *args):
        calls.append(args)
        if args == ("rev-parse", "--show-toplevel"):
            return str(Path(root).resolve()).encode()
        raise AssertionError("unsafe commit-ish reached git revision resolution")

    monkeypatch.setattr(module, "git", fake_git)
    with pytest.raises(ValueError, match="unsafe base commit-ish"):
        module.build_manifest(Path.cwd(), "--upload-pack=anything", {})
    assert calls == [("rev-parse", "--show-toplevel")]


def test_kuzu_benchmark_has_no_hardcoded_password_default():
    relative = "edge_memory/kuzu_cpg_engine.py"
    source = (ROOT / relative).read_text(encoding="utf-8")
    node = _function_node(relative, "benchmark_multihop_vs_neo4j")
    args = [*node.args.posonlyargs, *node.args.args]
    defaults = [None] * (len(args) - len(node.args.defaults)) + list(node.args.defaults)
    password_default = defaults[[arg.arg for arg in args].index("neo4j_password")]
    assert isinstance(password_default, ast.Constant) and password_default.value is None
    function_source = ast.get_source_segment(source, node) or ""
    assert 'os.environ.get("SHADOW_NEO4J_PASS")' in function_source
    assert 'os.environ.get("NEO4J_PASSWORD", "")' in function_source


def test_sync_lan_peers_come_from_ssot_and_weak_hashes_stay_absent():
    relative = "edge_memory/sync_unified_multi_graph.py"
    source = (ROOT / relative).read_text(encoding="utf-8")
    node = _function_node(relative, "_load_offline_lan_peer_hosts")
    namespace = {"json": json, "re": re, "ROOT_DIR": ROOT, "Path": Path}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / relative), "exec"), namespace)
    hosts = namespace["_load_offline_lan_peer_hosts"]()
    assert hosts
    assert all(not ipaddress.ip_address(host).is_loopback for host in hosts)
    tree = ast.parse(source)
    weak_calls = [
        call
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "hashlib"
        and call.func.attr in {"md5", "sha1"}
    ]
    assert weak_calls == []


def test_overwatch_hosts_come_from_current_ssot_without_non_loopback_ip_literals(monkeypatch):
    module = _load_module("pkg163_overwatch", "scripts/ops/shadow_overwatch_status.py")
    azure = json.loads((ROOT / "config" / "azure-targets.json").read_text(encoding="utf-8"))
    active = azure["pkg162_ersin5_active_config_sync_2026_12_29"]["active_values"]
    assert module.NODE_HOSTS["azure_vm1_host"] == active["vm1"]["public_ip"]
    assert module.NODE_HOSTS["azure_vm2_host"] == active["vm2"]["public_ip"]
    probed = []

    def fake_probe(host, port, *, timeout_s):
        probed.append((host, port))
        return {"host": host, "port": port, "reachable": False}

    monkeypatch.setattr(module, "_probe_tcp", fake_probe)
    module.collect_live_probes(skip_gcp_telemetry=True)
    assert (active["vm1"]["public_ip"], 22) in probed
    assert (active["vm2"]["public_ip"], 22) in probed
    source = (ROOT / "scripts/ops/shadow_overwatch_status.py").read_text(encoding="utf-8")
    addresses = re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", source)
    assert all(ipaddress.ip_address(address).is_loopback for address in addresses)
    assert "192.168.178.x" not in source


def test_overwatch_output_rejects_absolute_and_symlink_parent_paths(tmp_path):
    module = _load_module("pkg163_overwatch_output", "scripts/ops/shadow_overwatch_status.py")
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module._validate_output_path(_forbidden_output("absolute.json"))
    outside = _forbidden_output("symlink-target")
    link = tmp_path / "linked-parent"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not grant symlink creation")
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module._validate_output_path(link / "escape.json")


def test_overwatch_atomic_write_uses_nonpredictable_temp_and_validates_root(tmp_path):
    module = _load_module("pkg163_overwatch_atomic", "scripts/ops/shadow_overwatch_status.py")
    allowed = tmp_path / "allowed.txt"
    legacy_tmp = allowed.with_name(f".{allowed.name}.tmp.{os.getpid()}")
    legacy_tmp.write_text("sentinel", encoding="utf-8")
    module._atomic_write_text(allowed, "verified\n")
    assert allowed.read_text(encoding="utf-8") == "verified\n"
    assert legacy_tmp.read_text(encoding="utf-8") == "sentinel"
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module._atomic_write_text(_forbidden_output("overwatch.txt"), "blocked")


def test_overwatch_invalid_output_is_rejected_before_offline_report(monkeypatch):
    module = _load_module("pkg163_overwatch_early", "scripts/ops/shadow_overwatch_status.py")

    def unexpected_report(_root):
        raise AssertionError("offline report ran before output validation")

    monkeypatch.setattr(module, "collect_offline_ci_report", unexpected_report)
    with pytest.raises(ValueError, match="outside allowed SHADOW roots"):
        module.main(["--offline-ci", "--json-out", str(_forbidden_output("early-overwatch.json"))])


def test_overwatch_ssh_target_rejects_option_injection():
    module = _load_module("pkg163_overwatch_ssh", "scripts/ops/shadow_overwatch_status.py")
    with pytest.raises(ValueError, match="Unsafe SSH target"):
        module._probe_ssh_readonly("-oProxyCommand=anything")


def test_overwatch_missing_ssot_hosts_skip_network(monkeypatch):
    module = _load_module("pkg163_overwatch_missing", "scripts/ops/shadow_overwatch_status.py")
    for key in list(module.NODE_HOSTS):
        if key.endswith("_host") or key.endswith("_ssh_target"):
            monkeypatch.setitem(module.NODE_HOSTS, key, "")

    def unexpected_probe(_host, _port, *, timeout_s):
        raise AssertionError("empty host reached network probe")

    monkeypatch.setattr(module, "_probe_tcp", unexpected_probe)
    result = module.collect_live_probes(skip_gcp_telemetry=True)
    assert result["tcp"]
    assert all(probe["status"] == "NOT_CONFIGURED" for probe in result["tcp"].values())


def test_pkg163_is_wired_into_both_python_ci_suites_and_ersin5_bicep_stage():
    github_text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    ado_text = (ROOT / "azure-pipelines.yml").read_text(encoding="utf-8")
    github = yaml.safe_load(github_text)
    ado = yaml.safe_load(ado_text)
    test_path = "tests/test_pkg163_ci_security.py"
    python_run = next(
        step["run"]
        for step in github["jobs"]["python"]["steps"]
        if "python -m pytest" in step.get("run", "")
    )
    assert test_path in python_run
    ado_pytest = next(
        step["bash"]
        for stage in ado["stages"]
        if stage["stage"] == "Python"
        for job in stage["jobs"]
        for step in job["steps"]
        if "python -m pytest" in step.get("bash", "")
    )
    assert test_path in ado_pytest
    infra = next(stage for stage in ado["stages"] if stage["stage"] == "Infra")
    bicep_step = next(step for step in infra["jobs"][0]["steps"] if "az bicep build" in step.get("bash", ""))
    expected = {
        "bicep/shadow_dual_vm_ersin5.bicep",
        "bicep/shadow-cloud-fabric-hk.bicep",
        "bicep/otlp_acceptance_dcr.bicep",
    }
    for template in expected:
        assert template in bicep_step["bash"]
        assert (ROOT / template).is_file()
    assert "Ersin5 Bicep build" in bicep_step["displayName"]
