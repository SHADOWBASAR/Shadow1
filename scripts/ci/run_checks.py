"""Run the existing test suites and retain command-level evidence."""
from __future__ import annotations
import argparse, json, os, pathlib, shutil, subprocess, sys, time, tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts"
MANIFESTS = {"root": ROOT / "Cargo.toml", "controller": ROOT / "rust_controller/Cargo.toml", "movy-adapters": ROOT / "crates_movy_adapted/Cargo.toml"}

def nextest_junit_path(manifest: pathlib.Path) -> pathlib.Path:
    config = tomllib.loads((ROOT / ".config/nextest.toml").read_text(encoding="utf-8"))
    # Nextest's store is relative to the workspace, independently of CARGO_TARGET_DIR.
    store = pathlib.Path(config.get("store", {}).get("dir", "target/nextest"))
    report = pathlib.Path(config["profile"]["ci"]["junit"]["path"])
    return manifest.parent / store / "ci" / report

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("lane", choices=["rust", "python-unit", "integration"])
    parser.add_argument("--rust-runner", choices=["cargo", "nextest"], default="cargo")
    args = parser.parse_args()
    logs, results = OUT / "logs", OUT / "test-results"
    logs.mkdir(parents=True, exist_ok=True); results.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    for name in ("AZURE_OPENAI_API_KEY", "AZURE_FOUNDRY_API_KEY", "SHADOW_FOUNDRY_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENCLAW_GATEWAY_TOKEN"):
        env.pop(name, None)
    env["CARGO_TERM_COLOR"] = "never"
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + str(ROOT)
    target = pathlib.Path(env.get("CARGO_TARGET_DIR", ROOT / "target")).resolve()
    env["CARGO_TARGET_DIR"] = str(target)
    evidence = []
    def run(label: str, command: list[str]) -> None:
        start = time.monotonic()
        print(f"Running {label}: {' '.join(command)}", flush=True)
        with (logs / f"{label}.log").open("w", encoding="utf-8") as log:
            try:
                result = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=1800)
                code = result.returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                log.write(str(exc)); code = 1
        evidence.append({"check": label, "command": command, "exit_code": code, "duration_seconds": round(time.monotonic()-start, 3), "log": f"logs/{label}.log"})
        print(f"{label}: exit {code}", flush=True)
        if code:
            print((logs / f"{label}.log").read_text(encoding="utf-8", errors="replace")[-10000:], flush=True)
    if args.lane == "rust":
        for label, manifest in MANIFESTS.items():
            if args.rust_runner == "nextest":
                junit = nextest_junit_path(manifest)
                published = results / f"rust-{label}.xml"
                junit.unlink(missing_ok=True)
                published.unlink(missing_ok=True)
                run(f"rust-{label}", ["cargo", "nextest", "run", "--manifest-path", str(manifest), "--config-file", str(ROOT / ".config/nextest.toml"), "--profile", "ci", "--workspace", "--locked"])
                if junit.exists():
                    shutil.copyfile(junit, published)
                else:
                    evidence.append({"check": f"rust-{label}-junit", "exit_code": 1, "error": "nextest did not produce the required JUnit report"})
            else:
                run(f"rust-{label}", ["cargo", "test", "--manifest-path", str(manifest), "--workspace", "--all-targets", "--locked"])
            run(f"rust-{label}-doctests", ["cargo", "test", "--manifest-path", str(manifest), "--workspace", "--doc", "--locked"])
    elif args.lane == "python-unit":
        run("python-unit", [sys.executable, "-m", "pytest", "-q", "--ignore=tests/test_rust_controller_pipeline.py", f"--junitxml={results / 'python-unit.xml'}"])
    else:
        run("python-rust-integration", [sys.executable, "-m", "pytest", "-q", "tests/test_rust_controller_pipeline.py", f"--junitxml={results / 'python-rust-integration.xml'}"])
    (OUT / f"{args.lane}-summary.json").write_text(json.dumps({"lane": args.lane, "checks": evidence}, indent=2), encoding="utf-8")
    return int(any(item["exit_code"] != 0 for item in evidence))

if __name__ == "__main__":
    raise SystemExit(main())
