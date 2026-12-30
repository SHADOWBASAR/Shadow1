import glob, json, os, time

def main():
    paths = sorted(glob.glob("/srv/shadow/prod/movy_runs/*/output_latest/eval.json"))
    now = time.time()
    print(f"=== Movy Execution & Coverage Report across {len(paths)} targets ===")
    print(f"{'Target':<32} | {'Execs':<10} | {'Edges Hit':<10} | {'Seeds':<6} | {'Aborts':<9} | {'Crashes':<8} | {'Age (s)':<8}")
    print("-" * 95)
    
    total_execs = 0
    zero_exec_targets = []
    
    for p in paths:
        target = p.split("/")[5]
        try:
            mtime = os.path.getmtime(p)
            age_s = round(now - mtime, 1)
            with open(p) as f:
                d = json.load(f)
            execs = d.get("executions_total", 0)
            edges_hit = d.get("code_fb_edges_hit", d.get("coverage_hits", 0))
            seeds = d.get("seeds_counts", 0)
            aborts = d.get("abort_seeds", 0)
            crashes = d.get("crashes_count", 0)
            total_execs += execs
            
            if execs == 0:
                zero_exec_targets.append((target, age_s))
                
            print(f"{target:<32} | {execs:<10} | {edges_hit:<10} | {seeds:<6} | {aborts:<9} | {crashes:<8} | {age_s:<8}")
        except Exception as exc:
            print(f"{target:<32} | ERROR: {exc}")
            
    print("-" * 95)
    print(f"TOTAL EXECUTIONS ACROSS ALL TARGETS: {total_execs}")
    print(f"Targets with 0 executions: {len(zero_exec_targets)}")
    if zero_exec_targets:
        for t, age in zero_exec_targets:
            print(f"  - {t} (last modified {age}s ago)")

if __name__ == '__main__':
    main()
