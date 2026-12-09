import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect("35.242.243.240", username="User", key_filename=r"C:\Users\User\.ssh\google_compute_engine")

cmd = "cat ~/.sui/sui_config/client.yaml"
_, stdout, _ = ssh.exec_command(cmd)
print("CLIENT YAML:\n", stdout.read().decode())

cmd2 = "systemctl status sui-rpc-shim || ps aux | grep -i rpc"
_, stdout2, _ = ssh.exec_command(cmd2)
print("RPC SHIM STATUS:\n", stdout2.read().decode())

ssh.close()
