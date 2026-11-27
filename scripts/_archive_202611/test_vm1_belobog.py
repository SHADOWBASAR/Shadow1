import paramiko

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM1_IP = "35.242.243.240"

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
ssh.connect(VM1_IP, username="User", pkey=key, timeout=10.0)

commands = [
    "cat /mnt/disks/shadow-data/belobog_runs/run_onchain_verified/config.json",
    "ls -la /mnt/disks/shadow-data/belobog_runs/run_onchain_verified/crashes",
    "ls -la /mnt/disks/shadow-data/belobog_runs/run_onchain_navi/crashes",
    "cat /mnt/disks/shadow-data/belobog_runs/run_onchain_navi/config.json",
    "head -n 30 /mnt/disks/shadow-data/belobog_runs/run_onchain_verified/eval.json"
]

for cmd in commands:
    print(f"=== {cmd} ===")
    stdin, stdout, stderr = ssh.exec_command(cmd)
    print(stdout.read().decode('utf-8'))

ssh.close()
