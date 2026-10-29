"""================================================================================
SHADOW ASI-ARCH — Multi-Megabyte Sui Move, Prover, Belobog & Mainnet RPC Ingestor
File: cloud_platform/bulk_corpus_bigquery_and_vertex_ingest.py
Target Project: shadow-511912 | Dataset: shadow_asi_arch | Location: europe-west3
GCS Bucket: gs://shadow-511912-asi-arch-artifacts/vertex_rag_corpus/

Ingests:
  1. All cloned repositories in `external_frameworks/`:
     - `sui-prover` (Asymptotic Move Prover + Boogie backend + Sui Framework specs)
     - `belobog` (Concolic Move fuzzer + Z3 solver + built-in oracles)
     - `cetus-clmm-interface` & `integer-mate` (Cetus CLMM & fixed-point math)
     - `deepbookv3` (MystenLabs DeepBook V3 CLOB)
     - `sui-lending-protocol` (Scallop Lending & Spool)
     - `navi-smart-contracts` (NAVI Protocol Lending, Flashloan & Oracles)
  2. `C:\\Users\\User\\Desktop\\haki-sui-shadow` (Full Haki Sui Shadow repository)
  3. `ARCHITWEKTURIDEEN/_extracted_text/doc_01..doc_10` & `data/knowledge/`
  4. Live Sui Mainnet RPC (`https://fullnode.mainnet.sui.io:443`):
     - `sui_getNormalizedMoveModulesByPackage` for `0x1` (Move Stdlib), `0x2` (Sui Framework),
       `0x3` (Sui System), and `0xdee9` (DeepBook)
     - `suix_getLatestSuiSystemState` & `sui_getObject` (`0x6` Clock)

Populates BigQuery Tables (with `datacloud:antigravity` attribution):
  - `shadow-511912.shadow_asi_arch.full_sui_move_security_corpus` (Multi-MB JSONL)
  - `shadow-511912.shadow_asi_arch.canonical_module_nodes` (1,000+ real modules)
  - `shadow-511912.shadow_asi_arch.canonical_function_nodes` (6,000+ real functions)
  - `shadow-511912.shadow_asi_arch.live_sui_mainnet_normalized_modules` (Mainnet ABI)
  - `shadow-511912.shadow_asi_arch.kb3_laufzeitwissen` (Live Mainnet Epoch & Clock State)
================================================================================
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from google.cloud import bigquery, storage

os.environ["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
BUCKET_NAME = "shadow-511912-asi-arch-artifacts"
SUI_MAINNET_RPC = "https://sui-rpc.publicnode.com"
SUI_MAINNET_RPC_FALLBACKS = [
    "https://sui-rpc.publicnode.com",
    "https://mainnet.suiet.app",
    "https://fullnode.mainnet.sui.io:443",
]

SHADOW_ROOT = Path(r"C:\Users\User\Desktop\Shadow1")
HAKI_ROOT = Path(r"C:\Users\User\Desktop\haki-sui-shadow")
CORPUS_DIR = SHADOW_ROOT / "data" / "corpus"
CORPUS_JSONL_PATH = CORPUS_DIR / "full_sui_move_security_corpus.jsonl"
MODULES_JSONL_PATH = CORPUS_DIR / "canonical_module_nodes_bulk.jsonl"
FUNCTIONS_JSONL_PATH = CORPUS_DIR / "canonical_function_nodes_bulk.jsonl"
MAINNET_MODULES_JSONL_PATH = CORPUS_DIR / "live_sui_mainnet_normalized_modules.jsonl"
LAUFZEIT_JSONL_PATH = CORPUS_DIR / "kb3_laufzeitwissen_live.jsonl"


def rpc_call(method: str, params: List[Any]) -> Any:
    """Executes a JSON-RPC 2.0 call against Sui Mainnet Fullnode with multi-endpoint fallback."""
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": params,
    }).encode("utf-8")
    last_err = None
    for endpoint in SUI_MAINNET_RPC_FALLBACKS:
        try:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) shadow-asi-arch/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if "error" in body:
                    last_err = RuntimeError(f"RPC error on {method} at {endpoint}: {body['error']}")
                    continue
                return body.get("result")
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"All Sui Mainnet RPC endpoints failed for {method}: {last_err}")


def parse_move_ast_metadata(text: str, default_stem: str) -> Dict[str, Any]:
    """Extracts module name, structs, hot-potatoes, functions, and formal specs from Move code."""
    mod_match = re.search(r"module\s+([a-zA-Z0-9_]+\s*::\s*[a-zA-Z0-9_]+)", text)
    module_full = (
        re.sub(r"\s+", "", mod_match.group(1)) if mod_match else f"local::{default_stem}"
    )

    structs = []
    hot_potatoes = []
    for sm in re.finditer(
        r"(?:public\s+)?struct\s+([A-Za-z0-9_]+)(?:<[^>]+>)?(?:\s+has\s+([a-zA-Z0-9_,\s]+))?",
        text,
    ):
        sname = sm.group(1)
        abil_str = sm.group(2) or ""
        abils = [a.strip() for a in re.split(r"[,\s]+", abil_str) if a.strip()]
        is_hp = ("drop" not in abils) and ("key" not in abils) and ("store" not in abils)
        if is_hp:
            hot_potatoes.append(sname)
        structs.append({"name": sname, "abilities": abils, "is_hot_potato": is_hp})

    functions = []
    for fm in re.finditer(
        r"(public(?:\s*\(\s*(?:package|friend)\s*\))?\s+)?(entry\s+)?fun\s+([a-zA-Z0-9_]+)\s*(?:<[^>]*>)?\s*\(([^)]*)\)(?:\s*:\s*([^{;]+))?",
        text,
    ):
        vis = (fm.group(1) or "private").strip()
        is_entry = bool(fm.group(2))
        fname = fm.group(3)
        params = (fm.group(4) or "").strip()
        ret_type = (fm.group(5) or "()").strip()
        takes_mut = "&mut " in params
        functions.append({
            "name": fname,
            "visibility": vis,
            "is_entry": is_entry,
            "takes_mut_state": takes_mut,
            "params": params[:500],
            "return_type": ret_type[:200],
        })

    spec_clauses = re.findall(
        r"\b(ensures|requires|aborts_if|invariant|asserts)\b[^\n;]*", text
    )

    return {
        "module_full": module_full,
        "structs": structs,
        "hot_potatoes": hot_potatoes,
        "functions": functions,
        "spec_clause_count": len(spec_clauses),
    }


def classify_knowledge_store(path_str: str, ext: str) -> str:
    p_low = path_str.lower()
    if "sui-prover" in p_low or "belobog" in p_low or "spec" in p_low or "prover" in p_low:
        return "verifikationswissen"
    if ext in (".move", ".rs", ".toml", ".bicep", ".tf"):
        return "codewissen"
    if "graph" in p_low or "4map" in p_low or ".sql" in p_low:
        return "graphwissen"
    if "telemetry" in p_low or "mainnet" in p_low:
        return "laufzeitwissen"
    return "dokuwissen"


def collect_and_build_corpus() -> Dict[str, Any]:
    """Scans all local repositories and builds multi-megabyte JSONL files."""
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()

    scan_roots: List[Tuple[str, Path]] = [
        ("external_frameworks", SHADOW_ROOT / "external_frameworks"),
        ("architekturideen", SHADOW_ROOT / "ARCHITWEKTURIDEEN"),
        ("shadow_data_knowledge", SHADOW_ROOT / "data" / "knowledge"),
        ("shadow_src", SHADOW_ROOT / "src"),
        ("shadow_cloud_platform", SHADOW_ROOT / "cloud_platform"),
        ("shadow_packages", SHADOW_ROOT / "packages"),
    ]
    if HAKI_ROOT.exists():
        scan_roots.append(("haki_sui_shadow", HAKI_ROOT))

    allowed_exts = {".move", ".rs", ".toml", ".md", ".txt", ".json", ".sql", ".py", ".yaml", ".bicep", ".tf"}
    skip_dirs = {".git", "__pycache__", ".venv", "node_modules", ".pytest_cache", ".terraform"}

    corpus_records = 0
    module_records: Dict[str, Dict[str, Any]] = {}
    function_records: Dict[str, Dict[str, Any]] = {}

    with CORPUS_JSONL_PATH.open("w", encoding="utf-8") as f_corpus:
        for repo_tag, root_path in scan_roots:
            if not root_path.exists():
                continue
            for file_path in root_path.rglob("*"):
                if not file_path.is_file():
                    continue
                if any(part in skip_dirs for part in file_path.parts):
                    continue
                ext = file_path.suffix.lower()
                if ext not in allowed_exts:
                    continue
                try:
                    raw_bytes = file_path.read_bytes()
                except Exception:
                    continue
                if len(raw_bytes) == 0 or len(raw_bytes) > 2_500_000:
                    continue

                text = raw_bytes.decode("utf-8", errors="ignore")
                sha256 = hashlib.sha256(raw_bytes).hexdigest()
                rel_path = str(file_path.relative_to(root_path.parent)).replace("\\", "/")
                store_class = classify_knowledge_store(rel_path, ext)

                ast_meta: Dict[str, Any] = {}
                if ext == ".move":
                    ast_meta = parse_move_ast_metadata(text, file_path.stem)
                    mod_full = ast_meta["module_full"]
                    pkg_addr, _, mod_short = mod_full.partition("::")
                    if not mod_short:
                        mod_short = mod_full
                        pkg_addr = repo_tag

                    mod_node_id = f"MOD_{hashlib.md5((rel_path + '::' + mod_full).encode()).hexdigest()[:12].upper()}"
                    module_records[mod_node_id] = {
                        "node_id": mod_node_id,
                        "package_id": f"{repo_tag}::{pkg_addr}",
                        "module_name": mod_short,
                        "is_verified": ("spec" in text or "prover" in rel_path.lower()),
                        "has_hot_potatoes": len(ast_meta["hot_potatoes"]) > 0,
                        "bytecode_hash": sha256[:32],
                        "created_at": now_iso,
                    }

                    for fn in ast_meta["functions"]:
                        fn_node_id = f"FN_{hashlib.md5((mod_node_id + '::' + fn['name']).encode()).hexdigest()[:12].upper()}"
                        function_records[fn_node_id] = {
                            "node_id": fn_node_id,
                            "module_id": mod_node_id,
                            "function_name": fn["name"],
                            "visibility": fn["visibility"],
                            "is_entry": fn["is_entry"],
                            "takes_mut_state": fn["takes_mut_state"],
                            "created_at": now_iso,
                        }

                # Write chunked records (full content + overlapping 8KB windows for large files to maximize RAG & Prover recall)
                chunk_size = 8192
                overlap = 1024
                if len(text) <= chunk_size:
                    chunks = [text]
                else:
                    chunks = []
                    start = 0
                    while start < len(text):
                        chunks.append(text[start : start + chunk_size])
                        start += chunk_size - overlap

                for idx, chunk_text in enumerate(chunks):
                    doc_id = f"CORPUS-{sha256[:12]}-C{idx:03d}"
                    record = {
                        "doc_id": doc_id,
                        "repo_source": repo_tag,
                        "relative_path": rel_path,
                        "file_extension": ext,
                        "knowledge_store_class": store_class,
                        "chunk_index": idx,
                        "total_chunks": len(chunks),
                        "byte_length": len(chunk_text.encode("utf-8")),
                        "file_sha256": sha256,
                        "module_identifier": ast_meta.get("module_full", file_path.stem),
                        "struct_count": len(ast_meta.get("structs", [])),
                        "hot_potato_count": len(ast_meta.get("hot_potatoes", [])),
                        "function_count": len(ast_meta.get("functions", [])),
                        "spec_clause_count": ast_meta.get("spec_clause_count", 0),
                        "ast_summary_json": json.dumps(ast_meta) if ast_meta else "{}",
                        "content": chunk_text,
                        "ingested_at": now_iso,
                    }
                    f_corpus.write(json.dumps(record, ensure_ascii=False) + "\n")
                    corpus_records += 1

    return {
        "corpus_records": corpus_records,
        "module_records": module_records,
        "function_records": function_records,
    }


def ingest_live_sui_mainnet_state(
    module_records: Dict[str, Dict[str, Any]],
    function_records: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Queries live Sui Mainnet RPC (`https://fullnode.mainnet.sui.io:443`) for normalized Move modules & system state."""
    now_iso = datetime.now(timezone.utc).isoformat()
    mainnet_packages = [
        ("0x0000000000000000000000000000000000000000000000000000000000000001", "MoveStdlib_0x1"),
        ("0x0000000000000000000000000000000000000000000000000000000000000002", "SuiFramework_0x2"),
        ("0x0000000000000000000000000000000000000000000000000000000000000003", "SuiSystem_0x3"),
        ("0x000000000000000000000000000000000000000000000000000000000000dee9", "DeepBook_0xdee9"),
    ]

    normalized_rows = 0
    mainnet_functions_count = 0

    with MAINNET_MODULES_JSONL_PATH.open("w", encoding="utf-8") as f_norm, CORPUS_JSONL_PATH.open(
        "a", encoding="utf-8"
    ) as f_corpus:
        for pkg_id, pkg_label in mainnet_packages:
            try:
                modules_map = rpc_call("sui_getNormalizedMoveModulesByPackage", [pkg_id])
            except Exception as exc:
                print(f"[WARN] Mainnet RPC call for {pkg_label} ({pkg_id}) failed: {exc}")
                continue

            if not isinstance(modules_map, dict):
                continue

            for mod_name, mod_abi in modules_map.items():
                abi_json = json.dumps(mod_abi, ensure_ascii=False)
                abi_sha = hashlib.sha256(abi_json.encode("utf-8")).hexdigest()
                exposed_fns = mod_abi.get("exposedFunctions", {})
                structs_map = mod_abi.get("structs", {})
                friends_list = mod_abi.get("friends", [])

                # Check for hot potato structs in normalized ABI (abilities.abilities has neither Drop, Key, nor Store)
                has_hp = False
                for s_name, s_def in structs_map.items():
                    abil_set = set(s_def.get("abilities", {}).get("abilities", []))
                    if not abil_set.intersection({"Drop", "Key", "Store"}):
                        has_hp = True

                mod_node_id = f"MAINNET_MOD_{pkg_label}_{mod_name}".upper()[:64]
                module_records[mod_node_id] = {
                    "node_id": mod_node_id,
                    "package_id": pkg_id,
                    "module_name": mod_name,
                    "is_verified": True,
                    "has_hot_potatoes": has_hp,
                    "bytecode_hash": abi_sha[:32],
                    "created_at": now_iso,
                }

                for fn_name, fn_def in exposed_fns.items():
                    vis = str(fn_def.get("visibility", "Public")).lower()
                    is_entry = bool(fn_def.get("isEntry", False))
                    params_str = json.dumps(fn_def.get("parameters", []))
                    takes_mut = "MutableReference" in params_str
                    fn_node_id = f"MAINNET_FN_{pkg_label}_{mod_name}_{fn_name}".upper()[:64]
                    function_records[fn_node_id] = {
                        "node_id": fn_node_id,
                        "module_id": mod_node_id,
                        "function_name": fn_name,
                        "visibility": vis,
                        "is_entry": is_entry,
                        "takes_mut_state": takes_mut,
                        "created_at": now_iso,
                    }
                    mainnet_functions_count += 1

                norm_row = {
                    "module_key": f"{pkg_id}::{mod_name}",
                    "package_id": pkg_id,
                    "package_label": pkg_label,
                    "module_name": mod_name,
                    "file_format_version": int(mod_abi.get("fileFormatVersion", 6)),
                    "struct_count": len(structs_map),
                    "exposed_function_count": len(exposed_fns),
                    "friend_count": len(friends_list),
                    "has_hot_potatoes": has_hp,
                    "abi_sha256": abi_sha,
                    "structs_json": json.dumps(structs_map, ensure_ascii=False),
                    "exposed_functions_json": json.dumps(exposed_fns, ensure_ascii=False),
                    "full_normalized_abi_json": abi_json,
                    "fetched_from_rpc": SUI_MAINNET_RPC,
                    "ingested_at": now_iso,
                }
                f_norm.write(json.dumps(norm_row, ensure_ascii=False) + "\n")
                normalized_rows += 1

                # Also append full normalized mainnet ABI to full_sui_move_security_corpus.jsonl
                corpus_entry = {
                    "doc_id": f"MAINNET-ABI-{abi_sha[:12]}",
                    "repo_source": f"sui_mainnet_rpc_{pkg_label}",
                    "relative_path": f"mainnet/{pkg_id}/{mod_name}.abi.json",
                    "file_extension": ".abi.json",
                    "knowledge_store_class": "codewissen",
                    "chunk_index": 0,
                    "total_chunks": 1,
                    "byte_length": len(abi_json.encode("utf-8")),
                    "file_sha256": abi_sha,
                    "module_identifier": f"{pkg_id}::{mod_name}",
                    "struct_count": len(structs_map),
                    "hot_potato_count": 1 if has_hp else 0,
                    "function_count": len(exposed_fns),
                    "spec_clause_count": 0,
                    "ast_summary_json": json.dumps({
                        "package_label": pkg_label,
                        "structs": list(structs_map.keys()),
                        "exposed_functions": list(exposed_fns.keys()),
                    }),
                    "content": abi_json,
                    "ingested_at": now_iso,
                }
                f_corpus.write(json.dumps(corpus_entry, ensure_ascii=False) + "\n")

    # Fetch live Sui System State (`suix_getLatestSuiSystemState`) & `0x6` Clock (`sui_getObject`)
    laufzeit_rows = []
    try:
        sys_state = rpc_call("suix_getLatestSuiSystemState", [])
        clock_obj = rpc_call(
            "sui_getObject",
            [
                "0x0000000000000000000000000000000000000000000000000000000000000006",
                {"showContent": True, "showOwner": True},
            ],
        )
        epoch = int(sys_state.get("epoch", 0))
        ref_gas = int(sys_state.get("referenceGasPrice", 0))
        total_stake = int(sys_state.get("totalStake", 0))
        active_validators = len(sys_state.get("activeValidators", []))
        protocol_version = int(sys_state.get("protocolVersion", 0))
        clock_ts_ms = int(
            clock_obj.get("data", {})
            .get("content", {})
            .get("fields", {})
            .get("timestamp_ms", 0)
        )

        laufzeit_rows.append({
            "telemetry_id": f"MAINNET-SYS-EPOCH-{epoch}",
            "source_endpoint": SUI_MAINNET_RPC,
            "epoch": epoch,
            "protocol_version": protocol_version,
            "reference_gas_price_mist": ref_gas,
            "total_stake_mist": str(total_stake),
            "active_validators_count": active_validators,
            "clock_timestamp_ms": clock_ts_ms,
            "normalized_modules_ingested": normalized_rows,
            "normalized_functions_ingested": mainnet_functions_count,
            "raw_system_state_summary_json": json.dumps({
                "epoch": epoch,
                "protocolVersion": protocol_version,
                "referenceGasPrice": ref_gas,
                "totalStake": str(total_stake),
                "activeValidatorsCount": active_validators,
                "clockTimestampMs": clock_ts_ms,
                "safeMode": sys_state.get("safeMode"),
                "epochStartTimestampMs": sys_state.get("epochStartTimestampMs"),
            }),
            "recorded_at": now_iso,
        })
    except Exception as exc:
        print(f"[WARN] Failed to fetch suix_getLatestSuiSystemState: {exc}")

    with LAUFZEIT_JSONL_PATH.open("w", encoding="utf-8") as f_lz:
        for r in laufzeit_rows:
            f_lz.write(json.dumps(r, ensure_ascii=False) + "\n")

    return {
        "normalized_modules_count": normalized_rows,
        "mainnet_functions_count": mainnet_functions_count,
        "laufzeit_rows_count": len(laufzeit_rows),
        "latest_epoch": laufzeit_rows[0]["epoch"] if laufzeit_rows else None,
        "clock_timestamp_ms": laufzeit_rows[0]["clock_timestamp_ms"] if laufzeit_rows else None,
    }


def write_module_and_function_jsonl(
    module_records: Dict[str, Dict[str, Any]],
    function_records: Dict[str, Dict[str, Any]],
) -> None:
    with MODULES_JSONL_PATH.open("w", encoding="utf-8") as fm:
        for m in module_records.values():
            fm.write(json.dumps(m, ensure_ascii=False) + "\n")

    with FUNCTIONS_JSONL_PATH.open("w", encoding="utf-8") as ff:
        for fn in function_records.values():
            ff.write(json.dumps(fn, ensure_ascii=False) + "\n")


def load_jsonl_into_bigquery(
    client: bigquery.Client,
    jsonl_path: Path,
    table_name: str,
    schema: List[bigquery.SchemaField],
    write_disposition: str = bigquery.WriteDisposition.WRITE_TRUNCATE,
) -> Tuple[int, int]:
    """Loads a local JSONL file into BigQuery with `datacloud:antigravity` attribution."""
    table_id = f"{PROJECT_ID}.{DATASET_ID}.{table_name}"
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        schema=schema,
        write_disposition=write_disposition,
        labels={"datacloud": "antigravity"},
    )
    with jsonl_path.open("rb") as source_file:
        load_job = client.load_table_from_file(
            source_file, table_id, job_config=job_config
        )
    load_job.result()
    dest_table = client.get_table(table_id)
    return int(dest_table.num_rows), int(dest_table.num_bytes)


def upload_corpus_to_gcs(jsonl_path: Path) -> str:
    """Uploads the multi-megabyte corpus JSONL to GCS `vertex_rag_corpus/`."""
    storage_client = storage.Client(project=PROJECT_ID)
    bucket = storage_client.bucket(BUCKET_NAME)
    blob_name = f"vertex_rag_corpus/{jsonl_path.name}"
    blob = bucket.blob(blob_name)
    blob.upload_from_filename(str(jsonl_path))
    return f"gs://{BUCKET_NAME}/{blob_name}"


def main():
    t0 = time.perf_counter()
    print("=== Step 1: Scanning & Parsing Local Move, Prover, Belobog & DeFi Repositories ===")
    local_stats = collect_and_build_corpus()

    print("=== Step 2: Querying Live Sui Mainnet RPC (0x1, 0x2, 0x3, 0xdee9, 0x6 Clock & System State) ===")
    mainnet_stats = ingest_live_sui_mainnet_state(
        local_stats["module_records"], local_stats["function_records"]
    )

    write_module_and_function_jsonl(
        local_stats["module_records"], local_stats["function_records"]
    )

    corpus_size_bytes = CORPUS_JSONL_PATH.stat().st_size
    print(
        f"Generated {CORPUS_JSONL_PATH.name}: {corpus_size_bytes:,} bytes ({corpus_size_bytes / (1024 * 1024):.2f} MB)"
    )
    print(
        f"Total Unique Modules: {len(local_stats['module_records']):,} | Total Unique Functions: {len(local_stats['function_records']):,}"
    )

    print("=== Step 3: Loading Multi-Megabyte JSONL Datasets into BigQuery ===")
    bq_client = bigquery.Client(project=PROJECT_ID)

    corpus_schema = [
        bigquery.SchemaField("doc_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("repo_source", "STRING"),
        bigquery.SchemaField("relative_path", "STRING"),
        bigquery.SchemaField("file_extension", "STRING"),
        bigquery.SchemaField("knowledge_store_class", "STRING"),
        bigquery.SchemaField("chunk_index", "INT64"),
        bigquery.SchemaField("total_chunks", "INT64"),
        bigquery.SchemaField("byte_length", "INT64"),
        bigquery.SchemaField("file_sha256", "STRING"),
        bigquery.SchemaField("module_identifier", "STRING"),
        bigquery.SchemaField("struct_count", "INT64"),
        bigquery.SchemaField("hot_potato_count", "INT64"),
        bigquery.SchemaField("function_count", "INT64"),
        bigquery.SchemaField("spec_clause_count", "INT64"),
        bigquery.SchemaField("ast_summary_json", "STRING"),
        bigquery.SchemaField("content", "STRING"),
        bigquery.SchemaField("ingested_at", "TIMESTAMP"),
    ]
    c_rows, c_bytes = load_jsonl_into_bigquery(
        bq_client, CORPUS_JSONL_PATH, "full_sui_move_security_corpus", corpus_schema
    )

    mod_schema = [
        bigquery.SchemaField("node_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("package_id", "STRING"),
        bigquery.SchemaField("module_name", "STRING"),
        bigquery.SchemaField("is_verified", "BOOL"),
        bigquery.SchemaField("has_hot_potatoes", "BOOL"),
        bigquery.SchemaField("bytecode_hash", "STRING"),
        bigquery.SchemaField("created_at", "TIMESTAMP"),
    ]
    m_rows, m_bytes = load_jsonl_into_bigquery(
        bq_client,
        MODULES_JSONL_PATH,
        "canonical_module_nodes",
        mod_schema,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )

    fn_schema = [
        bigquery.SchemaField("node_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("module_id", "STRING"),
        bigquery.SchemaField("function_name", "STRING"),
        bigquery.SchemaField("visibility", "STRING"),
        bigquery.SchemaField("is_entry", "BOOL"),
        bigquery.SchemaField("takes_mut_state", "BOOL"),
        bigquery.SchemaField("created_at", "TIMESTAMP"),
    ]
    f_rows, f_bytes = load_jsonl_into_bigquery(
        bq_client,
        FUNCTIONS_JSONL_PATH,
        "canonical_function_nodes",
        fn_schema,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )

    norm_schema = [
        bigquery.SchemaField("module_key", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("package_id", "STRING"),
        bigquery.SchemaField("package_label", "STRING"),
        bigquery.SchemaField("module_name", "STRING"),
        bigquery.SchemaField("file_format_version", "INT64"),
        bigquery.SchemaField("struct_count", "INT64"),
        bigquery.SchemaField("exposed_function_count", "INT64"),
        bigquery.SchemaField("friend_count", "INT64"),
        bigquery.SchemaField("has_hot_potatoes", "BOOL"),
        bigquery.SchemaField("abi_sha256", "STRING"),
        bigquery.SchemaField("structs_json", "STRING"),
        bigquery.SchemaField("exposed_functions_json", "STRING"),
        bigquery.SchemaField("full_normalized_abi_json", "STRING"),
        bigquery.SchemaField("fetched_from_rpc", "STRING"),
        bigquery.SchemaField("ingested_at", "TIMESTAMP"),
    ]
    n_rows, n_bytes = load_jsonl_into_bigquery(
        bq_client,
        MAINNET_MODULES_JSONL_PATH,
        "live_sui_mainnet_normalized_modules",
        norm_schema,
    )

    lz_schema = [
        bigquery.SchemaField("telemetry_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("source_endpoint", "STRING"),
        bigquery.SchemaField("epoch", "INT64"),
        bigquery.SchemaField("protocol_version", "INT64"),
        bigquery.SchemaField("reference_gas_price_mist", "INT64"),
        bigquery.SchemaField("total_stake_mist", "STRING"),
        bigquery.SchemaField("active_validators_count", "INT64"),
        bigquery.SchemaField("clock_timestamp_ms", "INT64"),
        bigquery.SchemaField("normalized_modules_ingested", "INT64"),
        bigquery.SchemaField("normalized_functions_ingested", "INT64"),
        bigquery.SchemaField("raw_system_state_summary_json", "STRING"),
        bigquery.SchemaField("recorded_at", "TIMESTAMP"),
    ]
    l_rows, l_bytes = load_jsonl_into_bigquery(
        bq_client, LAUFZEIT_JSONL_PATH, "kb3_laufzeitwissen", lz_schema
    )

    print("=== Step 4: Uploading Multi-Megabyte Corpus to GCS Vertex RAG Bucket ===")
    gcs_uri = upload_corpus_to_gcs(CORPUS_JSONL_PATH)

    summary = {
        "status": "SUCCESS",
        "duration_sec": round(time.perf_counter() - t0, 2),
        "local_corpus_jsonl_path": str(CORPUS_JSONL_PATH),
        "local_corpus_bytes": corpus_size_bytes,
        "local_corpus_mb": round(corpus_size_bytes / (1024 * 1024), 2),
        "gcs_vertex_rag_uri": gcs_uri,
        "live_mainnet_rpc": mainnet_stats,
        "bigquery_tables_loaded": {
            "full_sui_move_security_corpus": {"rows": c_rows, "bytes": c_bytes},
            "canonical_module_nodes": {"rows": m_rows, "bytes": m_bytes},
            "canonical_function_nodes": {"rows": f_rows, "bytes": f_bytes},
            "live_sui_mainnet_normalized_modules": {"rows": n_rows, "bytes": n_bytes},
            "kb3_laufzeitwissen": {"rows": l_rows, "bytes": l_bytes},
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
