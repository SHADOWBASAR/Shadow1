import re

path = "/mnt/disks/shadow-data/packages/navi_prime_defensive_audit/sources/navi_prime.move"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# Preserve a copy for sui-prover specs
with open(path + ".specs_backup", "w", encoding="utf-8") as f:
    f.write(content)

# Remove legacy spec blocks
# Match 'spec <identifier> { ... }' or 'spec module { ... }'
# We strip lines from 'spec ' up to the closing brace
lines = content.splitlines()
out_lines = []
brace_count = 0
in_spec = False

for line in lines:
    stripped = line.strip()
    if not in_spec:
        if stripped.startswith("spec ") or stripped == "spec {":
            in_spec = True
            brace_count = line.count("{") - line.count("}")
            if brace_count == 0 and "{" in line:
                in_spec = False
            continue
        else:
            out_lines.append(line)
    else:
        brace_count += line.count("{") - line.count("}")
        if brace_count <= 0:
            in_spec = False

cleaned = "\n".join(out_lines)
with open(path, "w", encoding="utf-8") as f:
    f.write(cleaned)

print("SUCCESS: Cleaned navi_prime.move of legacy spec blocks. Line count:", len(out_lines))
