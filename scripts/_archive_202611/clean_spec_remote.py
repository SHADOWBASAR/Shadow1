import subprocess

def run_ssh(cmd):
    p = subprocess.run([
        'gcloud.cmd', 'compute', 'ssh', 'shadow-heavy-worker-spot',
        '--zone', 'europe-west3-a',
        '--command', cmd
    ], capture_output=True, text=True, timeout=30, shell=True)
    return p.stdout, p.stderr

def main():
    remote_script = '''
import re

path = "/mnt/disks/shadow-data/packages/navi_prime_defensive_audit/sources/navi_prime.move"
with open(path, "r") as f:
    content = f.read()

# Preserve a copy for sui-prover
with open(path + ".with_specs", "w") as f:
    f.write(content)

# Remove spec blocks for standard Move 2024 build and Belobog fuzzing
cleaned = re.sub(r'spec\\s+[^{]+\\{[^}]*\\}', '', content, flags=re.DOTALL)
cleaned = re.sub(r'spec\\s+module\\s*\\{[^}]*\\}', '', cleaned, flags=re.DOTALL)

with open(path, "w") as f:
    f.write(cleaned)

print("Saved specs copy and cleaned navi_prime.move")
'''
    out, err = run_ssh(f"python3 -c '{remote_script}'")
    print("OUT:", out)
    print("ERR:", err)

    out, err = run_ssh("cd /mnt/disks/shadow-data/packages/navi_prime_defensive_audit && /usr/local/bin/sui move build --build-env mainnet")
    print("BUILD OUT:", out)
    print("BUILD ERR:", err)

if __name__ == '__main__':
    main()
