#!/usr/bin/env python3
"""
Sync updated rust_controller source files from local Windows host to VM 1 and VM 2.
"""
import os
import tarfile
import tempfile
import paramiko

VMS = [
    {"name": "VM 1 (Heavy Fuzzer)", "ip": "35.242.243.240"},
    {"name": "VM 2 (Prover Cluster)", "ip": "35.246.204.23"}
]

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
LOCAL_SRC = "rust_controller/src"

def create_tarball():
    fd, path = tempfile.mkstemp(suffix=".tar.gz")
    os.close(fd)
    with tarfile.open(path, "w:gz") as tar:
        for root, dirs, files in os.walk("rust_controller"):
            if "target" in root:
                continue
            for f in files:
                full_path = os.path.join(root, f)
                rel_path = os.path.relpath(full_path, "rust_controller")
                tar.add(full_path, arcname=rel_path)
    return path

def sync_to_vm(vm):
    print(f"[*] Syncing to {vm['name']} ({vm['ip']})...")
    tar_path = create_tarball()
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
        ssh.connect(vm['ip'], username="User", pkey=key, timeout=10.0)
        
        sftp = ssh.open_sftp()
        remote_tar = "/tmp/rust_controller_full.tar.gz"
        sftp.put(tar_path, remote_tar)
        sftp.close()
        
        # Unpack on VM
        cmd = "mkdir -p /home/User/Shadow1/rust_controller && tar -xzf /tmp/rust_controller_full.tar.gz -C /home/User/Shadow1/rust_controller"
        stdin, stdout, stderr = ssh.exec_command(cmd)
        stdout.channel.recv_exit_status()
        
        # Verify cargo check on VM
        print(f"[*] Running cargo check on {vm['name']}...")
        check_cmd = "export PATH=\"$HOME/.cargo/bin:/usr/local/bin:$PATH\" && cd /home/User/Shadow1/rust_controller && cargo check 2>&1"
        stdin, stdout, stderr = ssh.exec_command(check_cmd)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode()
        if exit_code == 0:
            print(f"[OK] {vm['name']} cargo check succeeded!")
        else:
            print(f"[WARN] {vm['name']} cargo check returned {exit_code}:\n{out[:400]}")
            
        ssh.close()
    finally:
        if os.path.exists(tar_path):
            os.remove(tar_path)

def main():
    for vm in VMS:
        sync_to_vm(vm)
    print("[*] All VMs synced successfully.")

if __name__ == "__main__":
    main()
