#!/usr/bin/env python3
"""SHADOW Ersin5 Graph-Restore/Mirror (PKG162-ERSIN5-GRAPH-RESTORE-MIRROR).

Datierte, nicht-destruktive Staging-Wiederherstellung der Graph-/Memory-Bestaende
fuer die ersin5-VMs (VM1 20.7.147.218, VM2 20.84.49.17) aus:
  - LAN-Mirror ff@192.168.178.61:/home/ff/shadow1_mirror/{vm1,vm2}
    (datierte Generationen: vm1-Set Stand 2026-12-25T03:03Z, vm2-Set Stand
    2026-12-22T20:12Z; lanpc_graph_mirror_sync.sh PKG-132, rsync -a)
  - Jetson or@192.168.178.36:~/shadow1/data/memory{,/shadow_ipc}
    (Leontief-Trio live 2026-12-29T15:43Z, atomic-rename, pre/post-SHA stabil;
     kuzu_cpg_projection.arrow 2026-12-06)
  - Repo-Worktree feat/openclaw-sync HEAD 56d5a0b3405e8de6d2ace829f735f929f68fa5b6
    (data/knowledge_stores 5/5, data/corpus, data/memory, cloud_results_backup)

Ziele (NUR Staging, kein Produktivpfad, keine Units, kein pip):
  - VM2 (kanonischer Graph-Writer, Runbook 2026-12-29-ersin5-deployment-runbook.md
    Abschnitt 6.1.1): /srv/shadow/staging/graph-restore-20261229/ (volles Set)
  - VM1 (Movy-Rolle): nur generationsgebundene Movy/Leontief-Projektionen und
    Seed-/Control-Eingaben (vm1-projections/, jetson-live/, seeds/); keine
    pauschalen DB-Duplikate.

Regeln: F-27/F-28; keine Resets; Ladybug/pyarrow-Runtime erst nach Framework-/
Movy-Setup; ladybug_cpg_v27.lbug ist als REBUILD gefuehrt (zentrale Kopie
existiert nicht auf LAN/Jetson/Laptop; alte VMs gestoppt, Subscription
ReadOnlyDisabled). CFG_NEXT/DATA_DEP/TAINT_*/UPGRADED_FROM und kognitive
Bruecken gelten erst nach echtem Reader-Readback als gefuellt.
E1=dieses Skript + Manifeste + Reader-Logs; E2=0, E3=0,
full_loop_accepted=false. Keine Aktualitaetsbehauptung: alle Bestaende sind
datierte Snapshots.

Modi (python3, nur stdlib):
  manifest : Manifest-Zusammenfassung drucken
  verify   : sha256sum -c gegen manifest.sha256 im Staging-Root
  readers  : readers_vm.py im Staging-Root ausführen (full|reduced)
  plan     : Rebuild-Plan fuer ladybug_cpg_v27.lbug ausgeben (NICHT ausführen)
Exit-Codes: 0=OK, 1=Prueffehler, 2=Benutzungsfehler.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

STAGING_REL = "/srv/shadow/staging/graph-restore-20261229"
REBUILD_PARITY_TARGETS = {
    "vm1_gen": {
        "CpgNode": 10363, "AstNode": 42546, "CfgBlock": 43819,
        "CpgVectorNode": 18424, "FunctionNode": 7971, "TaintFlow": 2471,
        "DATA_DEP": 46445, "CFG_NEXT": 38334, "AST_CHILD": 42126,
        "CALLS_CPG": 17106, "CPG_ACQUIRES": 6478, "DualGraphNode": 174,
        "DomainPatternNode": 94,
    },
    "vm2_gen": {
        "CpgNode": 10363, "AstNode": 42546, "CfgBlock": 43819,
        "CpgVectorNode": 10363, "FunctionNode": 7873, "TaintFlow": 2471,
        "DATA_DEP": 46445, "CFG_NEXT": 38334, "CALLS_CPG": 17106,
    },
}
REBUILD_BUILDERS = [
    "edge_memory/tree_sitter_move_ingest.py",
    "edge_memory/sync_unified_multi_graph.py",
    "scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py",
    "scripts/ops/migrate_kuzu_to_ladybug_parquet.py",
]


def _root(args: argparse.Namespace) -> str:
    return args.root or STAGING_REL


def mode_manifest(args: argparse.Namespace) -> int:
    root = _root(args)
    path = os.path.join(root, "manifest.json")
    if not os.path.isfile(path):
        print("FEHLER: %s fehlt" % path)
        return 1
    with open(path, "r", encoding="utf-8") as fh:
        manifest = json.load(fh)
    print("schema        : %s" % manifest.get("schema"))
    print("task_id       : %s" % manifest.get("task_id"))
    print("created_utc   : %s" % manifest.get("created_utc"))
    print("target        : %s" % manifest.get("target"))
    print("repo_head     : %s" % manifest.get("repo_head"))
    files = manifest.get("files", [])
    total = sum(int(f.get("size_bytes", 0)) for f in files)
    print("files         : %d (%d bytes)" % (len(files), total))
    for f in files:
        print("  %-58s %10d  %s" % (f.get("path"), int(f.get("size_bytes", 0)), f.get("sha256", "")[:16] + "..."))
    for key in ("missing_not_recoverable_now",):
        if key in manifest:
            print("%s:" % key)
            for item in manifest[key]:
                print("  - %s" % item.split(" (")[0][:110])
    print("E2=0 E3=0 full_loop_accepted=false; datierte Snapshots, keine Aktualitaetsbehauptung")
    return 0


def mode_verify(args: argparse.Namespace) -> int:
    root = _root(args)
    manifest = os.path.join(root, "manifest.sha256")
    if not os.path.isfile(manifest):
        print("FEHLER: %s fehlt" % manifest)
        return 1
    proc = subprocess.run(["sha256sum", "-c", "manifest.sha256"], cwd=root,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ok = 0
    bad = []
    for line in proc.stdout.splitlines():
        if line.endswith(": OK"):
            ok += 1
        elif line.strip():
            bad.append(line)
    print("verify_root   : %s" % root)
    print("sha_rc        : %d" % proc.returncode)
    print("files_ok      : %d" % ok)
    print("files_failed  : %d" % len(bad))
    for line in bad[:20]:
        print("  FAIL %s" % line)
    return 0 if (proc.returncode == 0 and not bad) else 1


def mode_readers(args: argparse.Namespace) -> int:
    root = _root(args)
    script = os.path.join(root, "readers_vm.py")
    if not os.path.isfile(script):
        print("FEHLER: %s fehlt" % script)
        return 1
    mode = "reduced" if args.reduced else "full"
    proc = subprocess.run([sys.executable, script, mode], cwd=root,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(proc.stdout)
    print("readers_rc    : %d (mode=%s)" % (proc.returncode, mode))
    return proc.returncode


def mode_plan(args: argparse.Namespace) -> int:
    print("REBUILD-PLAN ladybug_cpg_v27.lbug (NICHT ausgefuehrt; Runtime-Gate aktiv)")
    print("Voraussetzungen:")
    print("  1. Framework-/Movy-Setup auf VM2 abgeschlossen (kanonischer Graph-Writer).")
    print("  2. Ladybug 0.24 + pyarrow installiert (keine pip-Installation ausserhalb")
    print("     des freigegebenen Setups; ladybug und kuzu niemals im selben Prozess).")
    print("  3. Corpus liegt gestagt: repo/full_sui_move_security_corpus.jsonl (5.004 Z.),")
    print("     repo/function_defect_eval_space_373740.jsonl.gz (373.740 Z.),")
    print("     repo/knowledge_stores/** (5/5 Stores).")
    print("Ablauf (deterministisch, auf VM2, Ziel /srv/shadow/prod NUR nach Gate):")
    for b in REBUILD_BUILDERS:
        print("  - %s" % b)
    print("Reader-Akzeptanz (echte Zaehlungen, keine Behauptung):")
    for gen, targets in REBUILD_PARITY_TARGETS.items():
        print("  %s: %s" % (gen, json.dumps(targets, sort_keys=True)))
    print("Akzeptanzgrenze: AstNode/CfgBlock/CFG_NEXT>0, DATA_DEP>0, TAINT_*>0,")
    print("UPGRADED_FROM>0, SophiaEpisode/CogneeFeedbackNode/DualGraphNode gefuellt,")
    print("W1..W11-Arrow generationengebunden (package_digest, checkpoint_seq, corpus_sha256).")
    print("Kennzeichnung: REBUILD, nicht exakte Wiederherstellung; E2=0, E3=0,")
    print("full_loop_accepted=false bis echte Reader-Zeugen vorliegen.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Ersin5 Graph-Restore/Mirror (staging-only, E1)")
    parser.add_argument("--root", help="Staging-Root (Default: %s)" % STAGING_REL)
    sub = parser.add_subparsers(dest="mode")
    sub.add_parser("manifest", help="Manifest-Zusammenfassung")
    sub.add_parser("verify", help="sha256sum -c Pruefung")
    p_readers = sub.add_parser("readers", help="Reader-Tests ausfuehren")
    p_readers.add_argument("--reduced", action="store_true", help="VM1-Reduced-Modus")
    sub.add_parser("plan", help="Rebuild-Plan ausgeben (nicht ausfuehren)")
    args = parser.parse_args()
    if args.mode == "manifest":
        return mode_manifest(args)
    if args.mode == "verify":
        return mode_verify(args)
    if args.mode == "readers":
        return mode_readers(args)
    if args.mode == "plan":
        return mode_plan(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
