from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from edge_memory import tree_sitter_move_ingest as ingest
from scripts.indexing import move_tree_sitter_probe as probe


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts" / "ops" / "install_move_tree_sitter_grammar.sh"
SOURCE_PIN = "1a27af4bf7ea29b0058c4d5b19ccc98f963f9b2e"


def test_canonical_grammar_precedes_worktree_and_legacy_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in probe.GRAMMAR_ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    candidates = probe.grammar_candidates(tmp_path)
    paths = [item["path"] for item in candidates]
    canonical = str(Path(probe.CANONICAL_MOVE_GRAMMAR))
    worktree = str(tmp_path / probe.GRAMMAR_FALLBACK_RELATIVE[0])
    legacy = str(Path(probe.GRAMMAR_FALLBACK_ABSOLUTE[0]))

    assert paths[0] == canonical
    assert paths.index(canonical) < paths.index(worktree) < paths.index(legacy)
    assert candidates[0]["source_hint"] == "canonical production grammar target"
    assert ingest.DEFAULT_MOVE_GRAMMAR == Path(probe.CANONICAL_MOVE_GRAMMAR)
    assert probe.CANONICAL_MOVE_GRAMMAR == "/srv/shadow/prod/runtime/tree-sitter/move.so"
    # The old /opt locations remain discovery-only fallbacks, never the default.
    assert any(item.startswith("/opt/") for item in probe.GRAMMAR_FALLBACK_ABSOLUTE)


def test_move_so_environment_override_is_the_authoritative_implicit_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    override = tmp_path / "staging-move.so"
    override.write_bytes(b"unit-test placeholder; native validation is covered on VM2")
    monkeypatch.setenv("SHADOW_TREE_SITTER_MOVE_SO", str(override))
    monkeypatch.setitem(sys.modules, "tree_sitter", SimpleNamespace())
    selected_paths: list[Path] = []
    parser = object()

    def fake_load(selected: Path, _runtime: object):
        selected_paths.append(selected)
        return parser, {
            "status": "TREE_SITTER_MOVE_VALIDATED",
            "path": str(selected),
            "sha256": "fixture",
        }

    monkeypatch.setattr(ingest, "_load_move_parser_candidate", fake_load)
    loaded, info = ingest.load_move_parser()

    assert loaded is parser
    assert selected_paths == [override.resolve()]
    assert info["path"] == str(override.resolve())
    assert info["grammar_candidates_checked"][0]["path"] == str(override.resolve())
    assert info["grammar_fallback_used"] is False


def test_installer_is_pinned_reproducible_and_production_gated() -> None:
    script = INSTALLER.read_text(encoding="utf-8")

    assert 'readonly SOURCE_REPO="https://github.com/MystenLabs/sui.git"' in script
    assert f'readonly SOURCE_PIN="{SOURCE_PIN}"' in script
    assert 'readonly CANONICAL_TARGET="/srv/shadow/prod/runtime/tree-sitter/move.so"' in script
    assert "git clone --quiet --filter=blob:none --sparse --no-checkout" in script
    assert 'fetch --quiet --depth 1 origin "$SOURCE_PIN"' in script
    assert 'checkout --quiet --detach "$SOURCE_PIN"' in script
    assert 'diff --quiet -- "$GRAMMAR_REL"' in script
    assert "gcc -shared -fPIC -O2 -std=c11" in script
    assert "ctypes.CDLL" in script
    assert 'b"\\x7fELF"' in script
    assert "\x7f" not in script
    assert "readelf -h" in script
    assert "nm -D --defined-only" in script
    assert 'sha256sum "$OUTPUT"' in script
    assert 'cmp -s "$OUTPUT" "$CANONICAL_TARGET"' in script
    assert '"$INSTALL" -eq 1' in script
    assert '--install requires the reviewed --expected-sha256 staging digest' in script
    assert '--install requires --production-install-ack $INSTALL_ACK_TOKEN' in script
    assert "staging/build paths must stay outside /srv/shadow/prod" in script
    assert '"production_writes": [os.environ["RECEIPT_CANONICAL_TARGET"]] if installed else []' in script


@pytest.mark.skipif(shutil.which("bash") is None, reason="Bash is not installed on this host")
def test_installer_bash_syntax() -> None:
    bash = shutil.which("bash") or "bash"
    launcher = subprocess.run([bash, "-c", "exit 0"], capture_output=True, text=True, check=False)
    if launcher.returncode != 0:
        pytest.skip("a Bash launcher exists but no Bash runtime is available (for example, an uninstalled WSL)")
    result = subprocess.run(
        [bash, "-n"],
        input=INSTALLER.read_text(encoding="utf-8"),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
