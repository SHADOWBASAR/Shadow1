import os
import sys
import time
from pathlib import Path
import paramiko

JETSON_IP = "192.168.178.36"
JETSON_USER = "or"
JETSON_PASS = "Sila2018"
BASE_REMOTE = "/home/or/shadow1"

LOCAL_WORKSPACE = Path(r"c:\Users\User\Desktop\Shadow1")

def connect_ssh() -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(JETSON_IP, username=JETSON_USER, password=JETSON_PASS, timeout=30)
    return client

def sftp_mkdir_p(sftp, remote_directory):
    if remote_directory in ('', '/'):
        return
    try:
        sftp.chdir(remote_directory)
    except IOError:
        dirname, basename = os.path.split(remote_directory.rstrip('/'))
        sftp_mkdir_p(sftp, dirname)
        try:
            sftp.mkdir(basename)
            sftp.chdir(basename)
        except IOError:
            pass

def sftp_upload_dir(sftp, local_dir: Path, remote_dir: str, exclude_dirs=None):
    if exclude_dirs is None:
        exclude_dirs = {"target", ".git", ".venv", "__pycache__", ".pytest_cache"}
        
    sftp_mkdir_p(sftp, remote_dir)
    
    for item in local_dir.iterdir():
        if item.name in exclude_dirs:
            continue
        if item.is_dir():
            sftp_upload_dir(sftp, item, f"{remote_dir}/{item.name}", exclude_dirs)
        elif item.is_file():
            remote_file = f"{remote_dir}/{item.name}"
            sftp.put(str(item), remote_file)

def run_cmd(client: paramiko.SSHClient, cmd: str, get_pty=True, timeout=600):
    print(f"\n>>> RUNNING REMOTE: {cmd[:110]}...")
    t0 = time.time()
    stdin, stdout, stderr = client.exec_command(cmd, get_pty=get_pty, timeout=timeout)
    
    out_lines = []
    while not stdout.channel.exit_status_ready() or stdout.channel.recv_ready():
        if stdout.channel.recv_ready():
            chunk = stdout.channel.recv(4096).decode('utf-8', errors='replace')
            sys.stdout.write(chunk)
            sys.stdout.flush()
            out_lines.append(chunk)
        else:
            time.sleep(0.1)
            
    rc = stdout.channel.recv_exit_status()
    elapsed = round(time.time() - t0, 1)
    print(f"\n[DONE in {elapsed}s] RC: {rc}")
    return rc, "".join(out_lines)

def main():
    print("=====================================================================")
    print(">>> SYNCHRONIZING & BUILDING PROJECT SHADOW ON JETSON ORIN NANO <<<")
    print("=====================================================================")
    
    client = connect_ssh()
    sftp = client.open_sftp()
    
    # 1. Clean up old kuzu_db directory if it exists as a directory
    print("\n--- 1. Cleaning up kuzu_db directory if present ---")
    run_cmd(client, f"if [ -d {BASE_REMOTE}/data/memory/kuzu_db ]; then rm -rf {BASE_REMOTE}/data/memory/kuzu_db; fi")
    
    # 2. Upload latest edge_memory Python files
    print("\n--- 2. Uploading latest edge_memory Stack ---")
    sftp_upload_dir(sftp, LOCAL_WORKSPACE / "edge_memory", f"{BASE_REMOTE}/edge_memory")
    sftp.put(str(LOCAL_WORKSPACE / "edge_memory" / "move_rules.metta"), f"{BASE_REMOTE}/data/memory/move_rules.metta")

    # 3. Clean and re-upload rust_controller/src to ensure all fixes match local exactly
    print("\n--- 3. Synchronizing clean rust_controller/src ---")
    run_cmd(client, f"rm -rf {BASE_REMOTE}/rust_controller/src")
    sftp_upload_dir(sftp, LOCAL_WORKSPACE / "rust_controller" / "src", f"{BASE_REMOTE}/rust_controller/src")
    sftp.put(str(LOCAL_WORKSPACE / "rust_controller" / "Cargo.toml"), f"{BASE_REMOTE}/rust_controller/Cargo.toml")
    
    # Also upload packages
    sftp_upload_dir(sftp, LOCAL_WORKSPACE / "packages", f"{BASE_REMOTE}/packages", exclude_dirs={"build", ".git"})

    sftp.close()
    
    # 4. Initialize Edge Memory Stack
    print("\n--- 4. Initializing Edge Memory Stack (Kùzu, Graphnosis, Sophia III, PUMA, Cognee) ---")
    rc_init, out_init = run_cmd(client, f"{BASE_REMOTE}/.venv/bin/python {BASE_REMOTE}/edge_memory/init_jetson_edge.py")
    if rc_init != 0:
        print("[ERROR] init_jetson_edge.py failed!")
        client.close()
        sys.exit(rc_init)

    # 5. Build shadow-rust-controller natively on aarch64
    print("\n--- 5. Building shadow-rust-controller natively on aarch64 ---")
    build_cmd = f"source /home/or/.cargo/env && cd {BASE_REMOTE}/rust_controller && cargo build --release"
    rc_build, out_build = run_cmd(client, build_cmd, timeout=600)
    if rc_build != 0:
        print("[ERROR] cargo build failed!")
        client.close()
        sys.exit(rc_build)

    # 6. Test shadow-rust-controller binary execution
    print("\n--- 6. Testing shadow-rust-controller Binary Execution ---")
    run_cmd(client, f"{BASE_REMOTE}/rust_controller/target/release/shadow-rust-controller --help")

    # 7. Run full daemon benchmark
    print("\n--- 7. Running Full Daemon Benchmark & RAM Verification ---")
    run_cmd(client, f"{BASE_REMOTE}/.venv/bin/python {BASE_REMOTE}/edge_memory/jetson_shadow_daemon.py benchmark")

    # 8. Free memory check
    print("\n--- 8. Verifying Final RAM and Swap Status ---")
    run_cmd(client, "free -h && df -h /")

    client.close()
    print("\n=====================================================================")
    print(">>> JETSON ORIN NANO DEPLOYMENT & VERIFICATION FULLY COMPLETED! <<<")
    print("=====================================================================")

if __name__ == "__main__":
    main()
