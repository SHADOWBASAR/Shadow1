"""Check tracked source for credential literals and missing workspace members."""
import json, pathlib, re, subprocess, sys, tomllib
ROOT = pathlib.Path(__file__).resolve().parents[2]
names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
patterns = {
    "github_token": r"\b(?:github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,})",
    "google_key": r"\bAIza[0-9A-Za-z_-]{25,}",
    "private_key": r"-----BEGIN(?:[ A-Z]*)PRIVATE KEY-----",
    "literal_credential": r"""(?i)(?:api[_-]?key|client[_-]?secret|subscription[_-]?key|password|access[_-]?token|refresh[_-]?token)["']?\s*[:=]\s*["']([A-Za-z0-9+/=_-]{24,})["']""",
}
errors = []
for name in filter(None, names):
    path = ROOT / name
    if not path.is_file(): continue
    if path.name == ".env" or path.suffix.lower() in (".pem", ".key", ".pfx", ".p12", ".ppk"):
        errors.append({"path": name, "reason": "credential file must not be tracked"}); continue
    try: text = path.read_text(encoding="utf-8")
    except (UnicodeError, OSError): continue
    for kind, pattern in patterns.items():
        for match in re.finditer(pattern, text):
            value = match.group(1) if kind == "literal_credential" else match.group(0)
            if kind == "literal_credential" and value.startswith(("YOUR_", "your_", "example", "EXAMPLE", "REPLACE", "placeholder", "DUMMY_")): continue
            errors.append({"path": name, "line": text.count("\n", 0, match.start())+1, "reason": kind})
for manifest in (ROOT / "Cargo.toml", ROOT / "crates_movy_adapted/Cargo.toml"):
    data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    for member in data.get("workspace", {}).get("members", []):
        if not (manifest.parent / member / "Cargo.toml").is_file():
            errors.append({"path": str(manifest.relative_to(ROOT)), "reason": f"missing workspace member {member}"})
print(json.dumps({"tracked_files": len(list(filter(None, names))), "errors": errors}, indent=2))
raise SystemExit(bool(errors))
