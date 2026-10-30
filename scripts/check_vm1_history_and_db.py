import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
echo "=== DISK USAGE ==="
df -h /mnt/disks/shadow-data/
ls -lh /mnt/disks/shadow-data/db /mnt/disks/shadow-data/test_fork_db /mnt/disks/shadow-data/sui_snapshots 2>/dev/null || true

echo "=== CHECK BASH HISTORY ==="
cat /home/User/.bash_history | grep -E "belobog|sui-fork|fork|fuzz" | tail -n 30 2>/dev/null || true
cat /root/.bash_history | grep -E "belobog|sui-fork|fork|fuzz" | tail -n 30 2>/dev/null || true
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()

