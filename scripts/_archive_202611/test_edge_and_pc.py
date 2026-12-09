import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect("192.168.178.36", username="or", password="Sila2018", timeout=10)

cmds = [
    "ls -la /home/or/shadow1/data/memory",
    "cat /home/or/shadow1/data/memory/latest_verified_bounties.json | head -n 30 || true",
    "ls -la /home/or/shadow1/data/knowledge_stores"
]

for cmd in cmds:
    print(f"=== Jetson: {cmd} ===")
    stdin, stdout, stderr = ssh.exec_command(cmd)
    print(stdout.read().decode('utf-8'))

ssh.close()
