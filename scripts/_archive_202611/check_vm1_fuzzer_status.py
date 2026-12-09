import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM1_IP = "35.242.243.240"

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
ssh.connect(VM1_IP, username="User", pkey=key, timeout=10.0)

commands = [
    ("LOG FILES", "ls -lh /mnt/disks/shadow-data/logs"),
    ("BELOBOG LOG CONTENT", "cat /mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log"),
    ("ACTIVE PROCESSES", "ps aux | grep -v grep | grep -E 'belobog|sui|fork|shim'"),
    ("MEMORY STATS", "free -h"),
]

for title, cmd in commands:
    print(f"=== {title} ===")
    stdin, stdout, stderr = ssh.exec_command(cmd)
    out = stdout.read().decode('utf-8', errors='replace')
    err = stderr.read().decode('utf-8', errors='replace')
    if out:
        print(out.strip())
    if err:
        print("[STDERR]", err.strip())
    print()

ssh.close()

