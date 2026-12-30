from pathlib import Path
import ast
import os
import pytest

ROOT = Path(__file__).resolve().parents[1] / "scripts" / "_archive_202611"
FILES = [
    "inspect_jetson_details.py",
    "inspect_jetson_shadow1.py",
    "read_all_cluster_data.py",
    "sync_all_findings_to_cluster.py",
    "verify_all_systems_comprehensive.py",
    "verify_cluster_5nodes.py",
    "verify_pc_and_jetson_datafeed.py",
    "cluster_return_channel.py",
    "export_and_sync_movy_graphs.py",
    "normalize_neo4j_finding_ids.py",
    "query_neo4j_findings.py",
]

def tree(name):
    return ast.parse((ROOT / name).read_text(encoding="utf-8"))

def password_keywords(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect":
            for kw in node.keywords:
                if kw.arg == "password":
                    yield kw.value

def password_defaults(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args.args + node.args.kwonlyargs
            defaults = node.args.defaults + node.args.kw_defaults
            for arg, default in zip(args[-len(defaults):] if defaults else [], defaults):
                if arg.arg == "password":
                    yield default

def neo4j_auth_values(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "driver":
            for kw in node.keywords:
                if kw.arg == "auth" and isinstance(kw.value, ast.Tuple) and len(kw.value.elts) == 2:
                    yield kw.value.elts[1]

@pytest.mark.parametrize("name", FILES)
def test_no_hardcoded_password_literals(name):
    tree_ = tree(name)
    assert all(not isinstance(v, ast.Constant) for v in password_keywords(tree_))
    assert all(not isinstance(v, ast.Constant) for v in password_defaults(tree_))

@pytest.mark.parametrize("name", FILES)
def test_no_hardcoded_neo4j_auth_literals(name):
    assert all(not isinstance(v, ast.Constant) for v in neo4j_auth_values(tree(name)))

@pytest.mark.parametrize("name", FILES)
def test_fail_closed_env_helper_is_module_level(name):
    tree_ = tree(name)
    helper = [n for n in tree_.body if isinstance(n, ast.FunctionDef) and n.name == "_shadow_required_env"]
    assert len(helper) == 1
    assert any(isinstance(n, ast.Import) and any(a.name == "os" for a in n.names) for n in ast.walk(tree_))

@pytest.mark.parametrize("name", FILES)
def test_password_defaults_use_env(name):
    for value in password_defaults(tree(name)):
        assert isinstance(value, ast.Call)
        assert isinstance(value.func, ast.Name) and value.func.id == "_shadow_required_env"

def test_env_helper_fail_closed_and_dummy_value():
    tree_ = tree(FILES[0])
    helper = next(n for n in tree_.body if isinstance(n, ast.FunctionDef) and n.name == "_shadow_required_env")
    module = ast.Module(body=[helper], type_ignores=[])
    namespace = {"os": os}
    exec(compile(ast.fix_missing_locations(module), "<helper>", "exec"), namespace)
    fn = namespace["_shadow_required_env"]
    os.environ.pop("SHADOW_JETSON_PASSWORD", None)
    with pytest.raises(RuntimeError, match="SHADOW_JETSON_PASSWORD"):
        fn("SHADOW_JETSON_PASSWORD")
    os.environ["SHADOW_JETSON_PASSWORD"] = "dummy-not-a-secret"
    assert fn("SHADOW_JETSON_PASSWORD") == "dummy-not-a-secret"
    os.environ.pop("SHADOW_JETSON_PASSWORD", None)
