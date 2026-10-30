import paramiko
import sys

GCP_KEY = r"C:\Users\User\.ssh\google_compute_engine"
VM2_IP = "34.159.159.59"

def run_tests():
    print(f"[*] Connecting to VM 2 ({VM2_IP})...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
    ssh.connect(VM2_IP, username="User", pkey=key, timeout=10.0)
    
    cmd = 'export PATH="$HOME/.cargo/bin:/usr/local/bin:$PATH" && cd /home/User/Shadow1/rust_controller && cargo test --test test_canonical_structures'
    print(f"[*] Running: {cmd}")
    stdin, stdout, stderr = ssh.exec_command(cmd)
    
    out = stdout.read().decode()
    err = stderr.read().decode()
    code = stdout.channel.recv_exit_status()
    ssh.close()
    
    print(f"[*] Exit code: {code}")
    print(out[-3000:] if len(out) > 3000 else out)
    if code != 0 and err:
        print("STDERR:", err[-1000:])

if __name__ == "__main__":
    run_tests()

