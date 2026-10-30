import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
/usr/local/bin/rust_controller daemon --help 2>&1
echo "=== BELOBOG SUBCOMMAND HELP ==="
/usr/local/bin/rust_controller belobog --help 2>&1
echo "=== PARALLAX SUBCOMMAND HELP ==="
/usr/local/bin/rust_controller parallax --help 2>&1
echo "=== AUDIT SUBCOMMAND HELP ==="
/usr/local/bin/rust_controller audit --help 2>&1
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()
