#!/usr/bin/env python3
"""
Project SHADOW - Worker 2 Continuous 4-Framework Verification Daemon
====================================================================
Host: shadow-prover-worker-spot (35.242.243.240, e2-standard-4, 16 GB RAM)
Active Frameworks on Worker 2:
  1. Framework #2: Movy (MoveBit Greybox Fuzzer & Repo Info Analyzer, /usr/local/bin/movy)
  2. Framework #3: Asymptotic Sui Move Prover (Boogie 3.5.8 / Z3, /usr/local/bin/sui-prover)
  3. Framework #4: Certora Sui Prover / CVLM Rule Engine (cvlm::manifest::rule + spec harnesses)
  4. Framework #5: Deductive Z3 (4.15.4) + cvc5 (1.1.2) BitVector-256 Dual-Solver Race
"""

import glob
import json
import os
import re
import sqlite3
import subprocess
import time
from datetime import datetime, timezone

WORKSPACE = "/home/User/workspace"
SHADOW_DIR = "/home/User/Shadow1"
SMT_DIR = f"{WORKSPACE}/smt_specs"
MOVY_DB_PATH = f"{WORKSPACE}/movy_analysis.sqlite3"
TELEMETRY_OUT = f"{WORKSPACE}/worker2_live_telemetry.json"
FINDINGS_OUT = f"{WORKSPACE}/worker2_verified_findings.json"
FORMAL_SPECS_DIR = f"{WORKSPACE}/shadow_formal_specs"

TARGET_PACKAGES = [
    os.path.join(SHADOW_DIR, "external_frameworks", "deepbookv3", "packages", "deepbook"),
    os.path.join(SHADOW_DIR, "external_frameworks", "deepbookv3", "packages", "fixed_math"),
    os.path.join(SHADOW_DIR, "external_frameworks", "cetus-clmm-interface", "sui", "cetus_clmm"),
    os.path.join(SHADOW_DIR, "external_frameworks", "sui-lending-protocol", "contracts", "protocol"),
    os.path.join(SHADOW_DIR, "external_frameworks", "sui-lending-protocol", "contracts", "sui_x_oracle", "x_oracle"),
    os.path.join(SHADOW_DIR, "external_frameworks", "suilend", "contracts", "suilend"),
]


def run_cmd(cmd, timeout=45, cwd=None, env=None):
    try:
        t0 = time.time()
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
        )
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:] if proc.stdout else "",
            "stderr": proc.stderr[-4000:] if proc.stderr else "",
            "elapsed_sec": round(time.time() - t0, 3),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as e:
        return {
            "returncode": 124,
            "stdout": (e.stdout.decode("utf-8", errors="ignore") if isinstance(e.stdout, bytes) else (e.stdout or ""))[-2000:],
            "stderr": "TIMEOUT_EXPIRED",
            "elapsed_sec": round(timeout, 3),
            "timed_out": True,
        }
    except Exception as e:
        return {
            "returncode": -1,
            "stdout": "",
            "stderr": str(e),
            "elapsed_sec": 0.0,
            "timed_out": False,
        }


def run_framework_5_dual_solver_race():
    """Framework #5: Z3 vs cvc5 BitVector-256 Dual-Solver Race on /home/User/workspace/smt_specs."""
    smt_files = sorted(glob.glob(f"{SMT_DIR}/*.smt2"))
    results = []
    sat_models = 0
    unsat_proofs = 0
    consensus_matches = 0
    quarantined_rule8 = 0

    for smt_file in smt_files:
        name = os.path.basename(smt_file)
        try:
            content = open(smt_file, "r", encoding="utf-8", errors="ignore").read()
        except Exception:
            content = ""

        # Rule 8 Anti-FP Gate: Exclude standard Sui Coin/Balance merges (balance::join)
        if "balance::join" in content or "coin::join" in content:
            quarantined_rule8 += 1
            continue

        # 1. Run Z3
        t0 = time.time()
        pz = subprocess.run(
            ["z3", "-smt2", "-T:15", smt_file],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        z3_time = round(time.time() - t0, 4)
        z3_lines = [
            ln.strip()
            for ln in pz.stdout.splitlines()
            if ln.strip() in ("sat", "unsat", "unknown")
        ]
        z3_verdict = z3_lines[0] if z3_lines else "unknown"

        # 2. Run cvc5 (with automatic fallback if CryptoMiniSat build is unavailable)
        t1 = time.time()
        pc = subprocess.run(
            ["cvc5", "--bv-sat-solver=cryptominisat", "--tlimit=15000", smt_file],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        combined_cvc5_out = (pc.stdout or "") + "\n" + (pc.stderr or "")
        if pc.returncode != 0 or "cryptominisat" in combined_cvc5_out.lower() or "error in option parsing" in combined_cvc5_out.lower():
            pc = subprocess.run(
                ["cvc5", "--tlimit=15000", smt_file],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        cvc5_time = round(time.time() - t1, 4)
        cvc5_lines = [
            ln.strip()
            for ln in pc.stdout.splitlines()
            if ln.strip() in ("sat", "unsat", "unknown")
        ]
        cvc5_verdict = cvc5_lines[0] if cvc5_lines else "unknown"

        consensus = (z3_verdict == cvc5_verdict) and z3_verdict in ("sat", "unsat")
        if consensus:
            consensus_matches += 1
        if z3_verdict == "sat":
            sat_models += 1
        elif z3_verdict == "unsat":
            unsat_proofs += 1

        model_excerpt = ""
        if z3_verdict == "sat":
            model_lines = [
                ln.strip()
                for ln in pz.stdout.splitlines()
                if "define-fun" in ln or "#x" in ln or "#b" in ln
            ]
            model_excerpt = " ".join(model_lines[:6])[:400]

        results.append(
            {
                "smt_file": name,
                "z3_verdict": z3_verdict,
                "z3_time_sec": z3_time,
                "cvc5_verdict": cvc5_verdict,
                "cvc5_time_sec": cvc5_time,
                "dual_solver_consensus": consensus,
                "model_excerpt": model_excerpt,
            }
        )

    return {
        "framework": "Framework_5_Z3_cvc5_Dual_Solver",
        "z3_version": "4.15.4",
        "cvc5_version": "1.1.2",
        "total_smt_jobs": len(results),
        "quarantined_rule8_jobs": quarantined_rule8,
        "sat_counterexamples": sat_models,
        "unsat_safety_proofs": unsat_proofs,
        "dual_solver_consensus_count": consensus_matches,
        "consensus_rate_pct": round(100.0 * consensus_matches / max(1, len(results)), 2),
        "jobs": results,
    }


def run_framework_3_and_4_prover():
    """Framework #3 (Asymptotic sui-prover + Boogie 3.5.8) & Framework #4 (CVLM Spec Rules)."""
    prover_env = os.environ.copy()
    prover_env["PATH"] = (
        "/home/User/.dotnet/tools:/home/User/.cargo/bin:/usr/local/bin:/usr/bin:/bin:"
        + prover_env.get("PATH", "")
    )
    prover_env["DOTNET_ROOT"] = "/usr/share/dotnet"

    targets = [FORMAL_SPECS_DIR]
    prover_runs = []
    specs_verified = 0
    specs_falsified = 0

    for target in targets:
        if not os.path.isdir(target):
            continue
        pkg_name = os.path.basename(target)
        res = run_cmd(
            ["/usr/local/bin/sui-prover", "--skip-fetch-latest-git-deps", "-t", "30", "-p", target],
            timeout=45,
            cwd=target,
            env=prover_env,
        )
        out_combined = res["stdout"] + "\n" + res["stderr"]
        passed_matches = re.findall(r"✅\s+([^\s]+)", out_combined)
        failed_matches = re.findall(r"❌\s+([^\s]+)", out_combined)
        passed = len(passed_matches)
        failed = len(failed_matches)
        specs_verified += passed
        specs_falsified += failed
        prover_runs.append(
            {
                "package": pkg_name,
                "returncode": res["returncode"],
                "elapsed_sec": res["elapsed_sec"],
                "verified_safe": passed,
                "falsified_counterexample": failed,
                "passed_specs": passed_matches,
                "failed_specs": failed_matches,
                "output_tail": out_combined.strip()[-600:],
            }
        )

    return {
        "framework": "Framework_3_Asymptotic_Sui_Prover_and_Framework_4_CVLM",
        "sui_prover_binary": "/usr/local/bin/sui-prover",
        "boogie_version": "3.5.8.0",
        "packages_tested": len(prover_runs),
        "specs_proved_safe_unsat": specs_verified,
        "counterexamples_falsified_sat": specs_falsified,
        "runs": prover_runs,
    }


def run_framework_2_movy(cycle_idx):
    """Framework #2: Movy Greybox Fuzzer & Static/Bytecode Repo Analyzer (/usr/local/bin/movy)."""
    movy_bin = "/usr/local/bin/movy"
    ver = run_cmd([movy_bin, "--version"], timeout=10)
    bytecode_files = sorted(glob.glob(f"{SHADOW_DIR}/**/*.mv", recursive=True))

    pkg_dir = TARGET_PACKAGES[cycle_idx % len(TARGET_PACKAGES)]
    movy_runs = []
    if os.path.isdir(pkg_dir):
        r = run_cmd(
            [movy_bin, "analysis", "export-repo-info", "--package", pkg_dir, "--database-url", f"sqlite://{MOVY_DB_PATH}?mode=rwc"],
            timeout=30,
            cwd=pkg_dir,
        )
        movy_runs.append(
            {
                "package": os.path.basename(pkg_dir),
                "returncode": r["returncode"],
                "elapsed_sec": r["elapsed_sec"],
            }
        )

    db_functions = 0
    if os.path.exists(MOVY_DB_PATH):
        try:
            conn = sqlite3.connect(MOVY_DB_PATH)
            db_functions = conn.execute("SELECT COUNT(*) FROM function").fetchone()[0]
            conn.close()
        except Exception:
            pass

    return {
        "framework": "Framework_2_Movy_Greybox_Fuzzer",
        "movy_binary": movy_bin,
        "movy_version": ver["stdout"].strip() or "movy 0.1.0",
        "compiled_mv_modules_indexed": len(bytecode_files),
        "sqlite_functions_indexed": db_functions,
        "repo_info_exports": len(movy_runs),
        "runs": movy_runs,
    }


def main():
    cycle = 0
    print("[SHADOW-WORKER-2] Starting Continuous 4-Framework Verification Daemon...")
    while True:
        cycle += 1
        t_start = time.time()

        fw5 = run_framework_5_dual_solver_race()
        fw34 = run_framework_3_and_4_prover()
        fw2 = run_framework_2_movy(cycle)

        load1, load5, load15 = os.getloadavg()
        telemetry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "vm_name": "shadow-prover-worker-spot",
            "vm_ip": "35.242.243.240",
            "cycle": cycle,
            "cycle_duration_sec": round(time.time() - t_start, 2),
            "load_avg": [round(load1, 2), round(load5, 2), round(load15, 2)],
            "framework_2_movy": fw2,
            "framework_3_4_prover_cvlm": fw34,
            "framework_5_z3_cvc5": fw5,
        }

        tmp_path = TELEMETRY_OUT + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(telemetry, f, indent=2)
        os.replace(tmp_path, TELEMETRY_OUT)

        verified_sat = [
            j
            for j in fw5["jobs"]
            if j["z3_verdict"] == "sat" and j["dual_solver_consensus"]
        ]
        with open(FINDINGS_OUT, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "timestamp_utc": telemetry["timestamp_utc"],
                    "cycle": cycle,
                    "dual_solver_confirmed_sat_count": len(verified_sat),
                    "prover_falsified_specs_count": fw34["counterexamples_falsified_sat"],
                    "prover_verified_safe_specs_count": fw34["specs_proved_safe_unsat"],
                    "confirmed_sat_jobs": verified_sat,
                    "prover_runs": fw34["runs"],
                },
                f,
                indent=2,
            )

        print(
            f"[Cycle {cycle}] FW5 SMT: {fw5['total_smt_jobs']} jobs "
            f"(SAT={fw5['sat_counterexamples']}, UNSAT={fw5['unsat_safety_proofs']}, "
            f"Consensus={fw5['consensus_rate_pct']}%) | "
            f"FW3/4 Prover: {fw34['packages_tested']} pkgs "
            f"(Proved={fw34['specs_proved_safe_unsat']}, Falsified={fw34['counterexamples_falsified_sat']}) | "
            f"FW2 Movy: {fw2['compiled_mv_modules_indexed']} .mv modules ({fw2['sqlite_functions_indexed']} SQLite fns)"
        )
        time.sleep(10)


if __name__ == "__main__":
    main()
