import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM1_IP = "35.242.243.240"

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
ssh.connect(VM1_IP, username="User", pkey=key, timeout=10.0)

test_script = """
python3 -c '
import urllib.request, json
payload = json.dumps({
    "jsonrpc": "2.0",
    "id": 1,
    "method": "sui_getObject",
    "params": ["0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76", {"showBcs": True}]
}).encode()
req = urllib.request.Request("http://127.0.0.1:9000", data=payload, headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req) as resp:
    res = json.loads(resp.read().decode())
    data = res.get("result", {}).get("data")
    print("DATA EXISTS:", data is not None)
    if data:
        print("KEYS:", list(data.keys()))
        print("BCS:", data.get("bcs"))
'
"""

stdin, stdout, stderr = ssh.exec_command(test_script)
print("TEST GET_OBJECT:")
print(stdout.read().decode('utf-8', errors='replace'))
print("STDERR:")
print(stderr.read().decode('utf-8', errors='replace'))
ssh.close()

