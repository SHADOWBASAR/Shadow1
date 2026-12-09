#!/usr/bin/env python3
import os
import sys
import subprocess
import time

def main():
    cmd = [
        "/usr/local/bin/belobog", "fuzz",
        "--attacker", "0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb",
        "--output", "/mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb",
        "--cache-db", "/mnt/disks/shadow-data/belobog_fork_db",
        "--rpc", "http://127.0.0.1:9000",
        "--debug-code-coverage", "65536",
        "--debug-eval-metrics",
        "--debug-eval-metrics-cycles", "10",
        "--time-limit", "86400",
        "--seed", "771122334455667788",
        "onchain",
        "--ptb-objects",
        "--struct-tags", "0x0000000000000000000000000000000000000000000000000000000000000002::sui::SUI",
        "--checkpoint", "341905794",
        "--address", "0x0000000000000000000000000000000000000000000000000000000000000001",
        "--address", "0x0000000000000000000000000000000000000000000000000000000000000002",
        "--address", "0x0000000000000000000000000000000000000000000000000000000000000003",
        "--address", "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        "--address", "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
        "--address", "0xee0041239b89564ce870a7dec5ddc5d114367ab94a1137e90aa0633cb76518e0",
        "--address", "0x000000000000000000000000000000000000000000000000000000000000dee9",
        "--address", "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
        "--object", "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
        "--object", "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
        "--object", "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",
        "--object", "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407",
        "--object", "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",
        "--object", "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1",
        "--object", "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",
        "--object", "0x0000000000000000000000000000000000000000000000000000000000000006",
    ]
    
    os.makedirs("/mnt/disks/shadow-data/belobog_fork_db", exist_ok=True)
    os.makedirs("/mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb", exist_ok=True)
    
    env = os.environ.copy()
    env["SUI_GRAPHQL_URL"] = "https://graphql.mainnet.sui.io/graphql"
    env["RUST_LOG"] = "info"
    
    log_file = open("/mnt/disks/shadow-data/logs/belobog_onchain_ptb.log", "w")
    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setpgrp
    )
    print(f"Started belobog onchain with PID {proc.pid}")
    time.sleep(3)
    if proc.poll() is not None:
        print(f"Belobog exited immediately with code {proc.returncode}")
        with open("/mnt/disks/shadow-data/logs/belobog_onchain_ptb.log", "r") as f:
            print("LOG TAIL:\n" + f.read())
    else:
        print("Belobog is running stably!")

if __name__ == "__main__":
    main()
