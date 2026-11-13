"""Apply a bounded correction to the known legacy exporter, retaining a backup."""
import ast
import sys
from pathlib import Path

path = Path(sys.argv[1])
original = path.read_text(encoding="utf-8")
marker = '# SHADOW recovery measured-series hook'
if marker in original:
    raise SystemExit('Recovery hook already present; no changes')
needle = '    return "\\n".join(output)'
if original.count(needle) != 1:
    raise SystemExit('Unexpected exporter layout; no changes')
remove = ('max(total_movy_objs, 61)', 'max(sophia_findings, 20)',
          'movy_exec_per_sec_sum_by_session', 'movy_effective_coverage_velocity_rate5m',
          'movy_gate_b_pass_ratio_rate15m', 'movy_invariant_violation_yield_per_1k_execs',
          'movy_fuzz_covered_edges_total', 'movy_fuzz_abort_total')
updated = '\n'.join(line for line in original.splitlines() if not any(term in line for term in remove)) + '\n'
hook = '''    # SHADOW recovery measured-series hook
    try:
        with open("/dev/shm/shadow_ipc/recovery-campaigns.prom", encoding="utf-8") as recovery:
            output.append(recovery.read())
    except FileNotFoundError:
        pass
'''
updated = updated.replace(needle, hook + needle)
ast.parse(updated)
backup = path.with_suffix('.py.before-recovery-metrics')
if backup.exists():
    raise SystemExit('Backup exists; review before applying')
backup.write_text(original)
path.write_text(updated)
print('Removed identified fixed/floored series; added measured recovery series. Backup:', backup)
