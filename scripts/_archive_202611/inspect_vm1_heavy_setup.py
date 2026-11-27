import paramiko

GCP_KEY = 'C:\\Users\\User\\.ssh\\google_compute_engine'
key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect('35.242.243.240', username='User', pkey=key, timeout=10.0)

cmds = [
    'tmux ls 2>&1 || screen -ls 2>&1 || echo "no tmux/screen"',
    'docker ps -a',
    'ps aux | grep -E "belobog|sui|fuzz|cargo|python" | grep -v grep',
    'ls -la /mnt/disks/shadow-data/',
    'find /home/User /mnt/disks/shadow-data -name "*.sh" -maxdepth 3 2>/dev/null',
    'history 50 | tail -n 30 2>/dev/null || cat ~/.bash_history | tail -n 40'
]

for cmd in cmds:
    print(f'=== {cmd} ===')
    stdin, stdout, stderr = ssh.exec_command(cmd)
    print(stdout.read().decode())

ssh.close()

