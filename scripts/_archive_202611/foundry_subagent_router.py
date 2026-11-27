"""Azure AI Foundry `model-router` Subagent & Co-Planner Bridge for Project SHADOW.

Always sends `"model": "model-router"` (2025-11-18, GlobalStandard, 500,000 TPM / 500 RPM) to:
https://sdsdas.azure-api.net/ich-2367-resource/openai/v1/chat/completions
Uses Windows SChannel (`curl.exe`) to avoid Python OpenSSL TLS renegotiation hangs.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from typing import Any

DEFAULT_ENDPOINT = "https://sdsdas.azure-api.net/ich-2367-resource/openai/v1/chat/completions"
DEFAULT_API_KEY = os.getenv("AZURE_FOUNDRY_API_KEY", "")
DEFAULT_MODEL = "model-router"


def call_foundry_subagent(
    prompt: str,
    system_prompt: str = (
        "Du bist der Lead Co-Architect & Formal Verification Subagent (Azure Foundry model-router, "
        "500.000 TPM) fuer Project SHADOW. Antworte direkt, strukturiert und technisch praezise auf Deutsch."
    ),
    max_completion_tokens: int = 8000,
    endpoint: str = DEFAULT_ENDPOINT,
    api_key: str = DEFAULT_API_KEY,
) -> dict[str, Any]:
    """Sends model='model-router' via curl.exe (Windows SChannel) to avoid OpenSSL TLS hangs."""
    payload = {
        "model": DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "max_completion_tokens": max_completion_tokens,
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
        json.dump(payload, tf, ensure_ascii=False)
        payload_path = tf.name
    try:
        cmd = [
            "curl.exe",
            "-sS",
            "--max-time",
            "300",
            "-X",
            "POST",
            endpoint,
            "-H",
            "Content-Type: application/json",
            "-H",
            f"api-key: {api_key}",
            "-H",
            f"Ocp-Apim-Subscription-Key: {api_key}",
            "-H",
            f"Authorization: Bearer {api_key}",
            "--data-binary",
            f"@{payload_path}",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        data = json.loads(proc.stdout)
        if "error" in data:
            raise RuntimeError(f"Foundry API Error: {data['error']}")
        return {
            "configured_model": DEFAULT_MODEL,
            "routed_model": data.get("model", DEFAULT_MODEL),
            "usage": data.get("usage", {}),
            "content": data["choices"][0]["message"].get("content", ""),
        }
    finally:
        if os.path.exists(payload_path):
            os.remove(payload_path)


def audit_rust_controller_modules(src_dir: pathlib.Path, output_file: pathlib.Path | None = None) -> None:
    files_summary = []
    compact_digest = []
    for p in sorted(src_dir.glob("*.rs")):
        txt = p.read_text(encoding="utf-8", errors="replace")
        lines = txt.splitlines()
        pub_items = [
            l.strip()
            for l in lines
            if l.strip().startswith(
                ("pub struct", "pub enum", "pub fn", "pub async fn", "pub trait", "pub mod", "pub const")
            )
        ]
        files_summary.append(
            {
                "file": p.name,
                "bytes": len(txt),
                "lines": len(lines),
                "pub_items": pub_items,
            }
        )
        compact_digest.append(
            f"=== {p.name} ({len(lines)} lines, {len(txt)} B) ===\n"
            + "\n".join(pub_items)
        )

    print("=== 1. RUST_CONTROLLER/SRC MODULE INVENTORY (NO CARGO TEST) ===")
    for f in files_summary:
        print(
            f"{f['file']:30} -> {f['lines']:4} lines | {f['bytes']:5} B | {len(f['pub_items']):2} pub symbols"
        )

    audit_prompt = (
        "# Status & Gap-Analyse: Project SHADOW Rust-Controller vs. Master-Architektur\n\n"
        "Erstelle einen ausfuehrlichen, gegliederten Markdown-Bericht auf Deutsch:\n"
        "1. Uebersicht: Vollstaendigkeit aller 19 Module in rust_controller/src/.\n"
        "2. Detailanalyse der 7 neuen Module (trigger_engine, scheduler_mmode, search_planner, storage_router, vm_execution_bridge, framework_adapters, generated_invariants).\n"
        "3. Die 6 konkreten offenen Integrationspunkte (main.rs Daemon-Loop, 15% UCB1-Explorationsreserve, Trigger 8 & 9 Methoden, Freigaberegeln 6 & 7 in result_schema.rs, Asymptotic sui-prover Schwester-Paket Pfad in vm_execution_bridge.rs, storage_router Neo4j-Failover).\n"
        "4. Synchronisations-Status mit 00-MASTER-ARCHITECTURE-PLAN.md, WORKTREE_INDEX.json und docs/01 bis docs/06.\n"
        "5. Klare Handlungsanweisung fuer den naechsten Schritt, sobald Flash auf der Cloud-VM die Arbeiten an 06 fertiggestellt hat.\n\n"
        + "\n\n".join(compact_digest)
    )

    res = call_foundry_subagent(prompt=audit_prompt, max_completion_tokens=8000)
    print("\n=== 2. AZURE FOUNDRY MODEL-ROUTER SUBAGENT AUDIT ===")
    print(f"Configured Deployment: {res['configured_model']} | Automatically Routed By Azure To: {res['routed_model']}")
    print(f"Usage: {res['usage']}\n")
    print(res["content"])

    if output_file:
        header = (
            f"<!-- Auto-generated by Azure Foundry model-router Subagent ({res['routed_model']}) -->\n"
            f"<!-- Date: 2026-10-29 | Usage: {res['usage']} -->\n\n"
        )
        output_file.write_text(header + res["content"], encoding="utf-8")
        print(f"\n[+] Gap-Bericht erfolgreich geschrieben nach: {output_file}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Project SHADOW Azure Foundry model-router Subagent")
    parser.add_argument("--audit-rust", action="store_true", help="Audit rust_controller/src modules")
    parser.add_argument("--prompt", type=str, default="", help="Custom prompt for the subagent")
    parser.add_argument("--output-file", type=str, default="", help="Write response to a file")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    out_p = pathlib.Path(args.output_file) if args.output_file else None

    if args.audit_rust:
        src_dir = pathlib.Path(r"c:\Users\User\Desktop\Shadow1\rust_controller\src")
        audit_rust_controller_modules(src_dir, output_file=out_p)
    elif args.prompt:
        res = call_foundry_subagent(prompt=args.prompt)
        print(f"[Deployment: {res['configured_model']} -> {res['routed_model']}]\n{res['content']}")
        if out_p:
            out_p.write_text(res["content"], encoding="utf-8")
            print(f"\n[+] Antwort geschrieben nach: {out_p}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
