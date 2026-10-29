import sys
import paramiko

def run_jetson_cmd(cmd: str, sudo: bool = False, password: str = "Sila2018"):
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect('192.168.178.36', username='or', password=password, timeout=30)
    
    if sudo:
        cmd = f"echo '{password}' | sudo -S {cmd}"
        
    print(f"=== EXEC: {cmd[:120]}... ===")
    stdin, stdout, stderr = client.exec_command(cmd, get_pty=True)
    out = stdout.read().decode('utf-8', errors='replace')
    err = stderr.read().decode('utf-8', errors='replace')
    rc = stdout.channel.recv_exit_status()
    print(f"RC: {rc}")
    print("STDOUT:")
    sys.stdout.buffer.write(out.encode('utf-8', errors='replace'))
    sys.stdout.buffer.write(b'\n')
    if err.strip():
        print("STDERR:")
        sys.stdout.buffer.write(err.encode('utf-8', errors='replace'))
        sys.stdout.buffer.write(b'\n')
    sys.stdout.flush()
    client.close()
    return rc, out, err

if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_jetson_cmd(" ".join(sys.argv[1:]))
    else:
        run_jetson_cmd("python3 --version; which cargo; which rustc; which git")
