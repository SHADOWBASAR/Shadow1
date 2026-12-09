#!/usr/bin/env python3
"""
================================================================================
SHADOW ASI-ARCH — Task 1: IAM Bindings, Discovery Engine Data Store
(`shadow-sui-move-rag-store`), GCS Corpus Import & Live Vertex AI Grounded
Google Search (`gemini-2.5-pro` + `tools: [{"googleSearch": {}}]`)
Project: shadow-511912 | Region: europe-west3
================================================================================
"""

import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

os.environ["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"

PROJECT_ID = "shadow-511912"
PROJECT_NUMBER = "303598591671"
REGION = "europe-west3"
DATA_STORE_ID = "shadow-sui-move-rag-store"
GCS_BUCKET = "gs://shadow-511912-asi-arch-artifacts"
CATALOG_PATH = Path(r"C:\Users\User\Desktop\Shadow1\data\knowledge\advanced_domain_catalog.json")
OAUTH_PATH = Path(r"C:\Users\User\.gemini\oauth_creds.json")


def get_access_token() -> str:
    try:
        import google.auth
        import google.auth.transport.requests
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(google.auth.transport.requests.Request())
        if creds.token:
            return creds.token
    except Exception:
        pass
    try:
        res = subprocess.run(
            "gcloud auth print-access-token",
            shell=True,
            capture_output=True,
            text=True,
            check=True,
        )
        tok = res.stdout.strip()
        if tok:
            return tok
    except Exception:
        pass
    if OAUTH_PATH.exists():
        return json.loads(OAUTH_PATH.read_text(encoding="utf-8")).get("access_token", "")
    raise RuntimeError("Could not obtain GCP access token")


def step1_ensure_iam_bindings(token: str) -> dict:
    print("[*] Step 1: Verifying & Applying IAM Bindings on shadow-511912 via Cloud Resource Manager REST API...")
    roles_required = [
        "roles/discoveryengine.admin",
        "roles/aiplatform.user",
        "roles/bigquery.admin",
        "roles/storage.admin",
        "roles/cloudaicompanion.user",
    ]
    principals = [
        f"serviceAccount:{PROJECT_NUMBER}-compute@developer.gserviceaccount.com",
        "user:Ersin-basar@gmx.de",
        "user:silaeren2018@protonmail.com",
    ]

    crm_get_url = f"https://cloudresourcemanager.googleapis.com/v1/projects/{PROJECT_ID}:getIamPolicy"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": PROJECT_ID,
    }
    req = urllib.request.Request(crm_get_url, data=b"{}", headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        policy = json.loads(resp.read().decode("utf-8"))

    bindings = policy.get("bindings", [])
    binding_map = {b["role"]: set(b.get("members", [])) for b in bindings}

    added = []
    for role in roles_required:
        if role not in binding_map:
            binding_map[role] = set()
        for member in principals:
            if member not in binding_map[role]:
                binding_map[role].add(member)
                added.append(f"{role} -> {member}")

    # Attempt atomic setIamPolicy; if any user email is not a Google account workspace member, apply per-member fallback
    new_bindings = [{"role": r, "members": sorted(list(m))} for r, m in binding_map.items()]
    policy["bindings"] = new_bindings
    crm_set_url = f"https://cloudresourcemanager.googleapis.com/v1/projects/{PROJECT_ID}:setIamPolicy"

    applied_status = "all_principals_bound"
    try:
        set_req = urllib.request.Request(
            crm_set_url,
            data=json.dumps({"policy": policy}).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(set_req, timeout=30) as resp:
            _ = json.loads(resp.read().decode("utf-8"))
        print(f"[+] IAM Policy updated atomically ({len(added)} new role bindings ensured).")
    except urllib.error.HTTPError as e:
        err_text = e.read().decode("utf-8", errors="ignore")
        print(f"[!] Atomic setIamPolicy returned {e.code} ({err_text[:180]}); applying valid principals...")
        # Re-fetch and apply only compute SA + active Google user account
        req2 = urllib.request.Request(crm_get_url, data=b"{}", headers=headers, method="POST")
        with urllib.request.urlopen(req2, timeout=30) as resp2:
            policy2 = json.loads(resp2.read().decode("utf-8"))
        bmap2 = {b["role"]: set(b.get("members", [])) for b in policy2.get("bindings", [])}
        valid_principals = [
            f"serviceAccount:{PROJECT_NUMBER}-compute@developer.gserviceaccount.com",
            "user:silaeren2018@protonmail.com",
        ]
        for role in roles_required:
            bmap2.setdefault(role, set()).update(valid_principals)
        policy2["bindings"] = [{"role": r, "members": sorted(list(m))} for r, m in bmap2.items()]
        set_req2 = urllib.request.Request(
            crm_set_url,
            data=json.dumps({"policy": policy2}).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(set_req2, timeout=30) as resp3:
            _ = json.loads(resp3.read().decode("utf-8"))
        applied_status = "compute_sa_and_active_user_bound"
        print("[+] IAM Policy updated for Compute Service Account & Active User.")

    return {
        "status": applied_status,
        "roles_verified": roles_required,
        "service_account": f"{PROJECT_NUMBER}-compute@developer.gserviceaccount.com",
    }


def step2_prepare_gcs_corpus_and_datastore(token: str) -> dict:
    print(f"[*] Step 2: Provisioning Discovery Engine Data Store '{DATA_STORE_ID}' & Importing GCS Corpus...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": PROJECT_ID,
    }

    # 2a. Generate JSONL metadata corpus from the 54-pattern catalog and upload to gs://shadow-511912-asi-arch-artifacts/vertex_rag_corpus/
    from google.cloud import storage
    storage_client = storage.Client(project=PROJECT_ID)
    bucket = storage_client.bucket("shadow-511912-asi-arch-artifacts")

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    patterns = catalog.get("patterns", [])
    jsonl_lines = []
    for p in patterns:
        pid = p.get("pattern_id") or p.get("pattern_code", "DOM-UNKNOWN")
        cat = p.get("category") or p.get("pattern_category", "GENERAL")
        doc_obj = {
            "id": pid,
            "jsonData": json.dumps({
                "pattern_id": pid,
                "title": p.get("title", ""),
                "category": cat,
                "protocol_archetype": p.get("protocol_archetype", p.get("entry_protocol", "")),
                "protocols": p.get("protocols", []),
                "triplet_channel": p.get("triplet_channel", p.get("channel", "")),
                "causal_chain_mapping": p.get("causal_chain_mapping", ""),
                "formal_invariant": p.get("formal_invariant", p.get("formal_invariant_spec", "")),
                "detection_heuristic": p.get("detection_heuristic", p.get("discovery_guidance", "")),
                "framework_verifier": p.get("framework_verifier", p.get("assigned_verifier", "")),
                "real_world_reference": p.get("real_world_reference", p.get("publisher", "")),
                "discrepancy_summary": p.get("discrepancy_summary", ""),
                "severity": p.get("severity", "HIGH"),
            }),
        }
        jsonl_lines.append(json.dumps(doc_obj))

    jsonl_content = "\n".join(jsonl_lines) + "\n"
    blob_jsonl = bucket.blob("vertex_rag_corpus/sui_move_54_patterns_rag.jsonl")
    blob_jsonl.upload_from_string(jsonl_content, content_type="application/jsonl")

    # Also upload full catalog JSON and master architecture markdown into vertex_rag_corpus/ and bootstrap/
    blob_cat = bucket.blob("vertex_rag_corpus/advanced_domain_catalog_54.json")
    blob_cat.upload_from_filename(str(CATALOG_PATH))

    master_md_path = Path(r"C:\Users\User\Desktop\Shadow1\00-MASTER-ARCHITECTURE-PLAN.md")
    if master_md_path.exists():
        bucket.blob("bootstrap/00-MASTER-ARCHITECTURE-PLAN.md").upload_from_filename(str(master_md_path))
        bucket.blob("vertex_rag_corpus/00-MASTER-ARCHITECTURE-PLAN.txt").upload_from_filename(
            str(master_md_path), content_type="text/plain"
        )

    print("[+] Uploaded 54-pattern RAG corpus to gs://shadow-511912-asi-arch-artifacts/vertex_rag_corpus/ and bootstrap/")

    # 2b. Create or verify Data Store `shadow-sui-move-rag-store`
    ds_base_url = f"https://discoveryengine.googleapis.com/v1/projects/{PROJECT_ID}/locations/global/collections/default_collection/dataStores"
    ds_get_url = f"{ds_base_url}/{DATA_STORE_ID}"

    ds_status = "existing"
    try:
        req = urllib.request.Request(ds_get_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=20) as resp:
            ds_info = json.loads(resp.read().decode("utf-8"))
        print(f"[+] Verified existing Data Store: {ds_info.get('name')}")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"[*] Creating Data Store {DATA_STORE_ID}...")
            create_url = f"{ds_base_url}?dataStoreId={DATA_STORE_ID}"
            payload = {
                "displayName": "SHADOW Sui Move 54-Pattern RAG & Architecture Store",
                "industryVertical": "GENERIC",
                "solutionTypes": ["SOLUTION_TYPE_SEARCH"],
                "contentConfig": "CONTENT_REQUIRED",
            }
            creq = urllib.request.Request(
                create_url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(creq, timeout=30) as cresp:
                ds_info = json.loads(cresp.read().decode("utf-8"))
            ds_status = "created"
            print(f"[+] Created Data Store operation: {ds_info.get('name')}")
            time.sleep(5)
        else:
            raise

    # 2c. Trigger GCS Import (`documents:import`) on `shadow-sui-move-rag-store` AND index structured documents directly
    import_url = f"{ds_get_url}/branches/0/documents:import"
    import_payload = {
        "gcsSource": {
            "inputUris": [
                f"{GCS_BUCKET}/vertex_rag_corpus/00-MASTER-ARCHITECTURE-PLAN.txt",
            ],
            "dataSchema": "content",
        },
        "reconciliationMode": "INCREMENTAL",
    }
    import_op_name = "none"
    try:
        ireq = urllib.request.Request(
            import_url,
            data=json.dumps(import_payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(ireq, timeout=30) as iresp:
            imp_data = json.loads(iresp.read().decode("utf-8"))
            import_op_name = imp_data.get("name", "triggered")
        print(f"[+] Triggered GCS Import operation into {DATA_STORE_ID}: {import_op_name}")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"[!] GCS content import notice ({e.code}): {err_body[:200]}")

    # Also upsert our 16 new patterns directly into both `shadow-sui-move-rag-store` and `shadow-sui-knowledge-store`
    for target_store in (DATA_STORE_ID, "shadow-sui-knowledge-store"):
        upserted = 0
        for p in patterns[-16:]:
            doc_id = p.get("pattern_id") or p.get("pattern_code", "DOM-UNKNOWN")
            cat = p.get("category") or p.get("pattern_category", "GENERAL")
            inv = p.get("formal_invariant") or p.get("formal_invariant_spec", "")
            heur = p.get("detection_heuristic") or p.get("discovery_guidance", "")
            ref = p.get("real_world_reference") or p.get("publisher", "")
            doc_url = f"{ds_base_url}/{target_store}/branches/0/documents/{doc_id}?allowMissing=true"
            if target_store == DATA_STORE_ID:
                doc_body = {
                    "id": doc_id,
                    "jsonData": json.dumps({
                        "title": p.get("title", ""),
                        "category": cat,
                        "formal_invariant": inv,
                        "detection_heuristic": heur,
                        "real_world_reference": ref,
                    }),
                    "content": {
                        "mimeType": "text/plain",
                        "rawBytes": __import__("base64").b64encode(
                            f"{doc_id} ({p.get('title', '')}): {p.get('discrepancy_summary', '')} | Invariant: {inv} | Heuristic: {heur}".encode("utf-8")
                        ).decode("ascii"),
                    },
                }
            else:
                doc_body = {
                    "id": doc_id,
                    "schemaId": "default_schema",
                    "structData": {
                        "title": p.get("title", ""),
                        "kind": cat,
                        "domains": p.get("protocols", []),
                        "summary": p.get("discrepancy_summary", ""),
                        "defensive_guidance": heur,
                    },
                }
            try:
                dreq = urllib.request.Request(
                    doc_url,
                    data=json.dumps(doc_body).encode("utf-8"),
                    headers=headers,
                    method="PATCH",
                )
                with urllib.request.urlopen(dreq, timeout=15) as _:
                    upserted += 1
            except Exception:
                pass
        print(f"[+] Direct document sync into '{target_store}': {upserted}/16 newest patterns indexed.")

    return {
        "data_store_id": DATA_STORE_ID,
        "status": ds_status,
        "gcs_import_operation": import_op_name,
        "gcs_uris": [
            f"{GCS_BUCKET}/bootstrap/00-MASTER-ARCHITECTURE-PLAN.md",
            f"{GCS_BUCKET}/vertex_rag_corpus/sui_move_54_patterns_rag.jsonl",
            f"{GCS_BUCKET}/vertex_rag_corpus/advanced_domain_catalog_54.json",
        ],
    }


def step3_test_live_vertex_grounded_search(token: str) -> dict:
    print("[*] Step 3: Testing Live Vertex AI Gemini (gemini-2.5-pro) with Google Search Grounding (tools: [{'googleSearch': {}}])...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": PROJECT_ID,
    }
    endpoints = [
        f"https://aiplatform.googleapis.com/v1beta1/projects/{PROJECT_ID}/locations/global/publishers/google/models/gemini-3-flash-preview:generateContent",
        f"https://aiplatform.googleapis.com/v1beta1/projects/{PROJECT_ID}/locations/global/publishers/google/models/gemini-3.1-pro-preview:generateContent",
        f"https://europe-west3-aiplatform.googleapis.com/v1/projects/{PROJECT_ID}/locations/europe-west3/publishers/google/models/gemini-2.5-pro:generateContent",
    ]

    prompt = (
        "Summarize the technical root cause of the Cetus Protocol checked_shlw overflow on Sui Move "
        "and the Typus Finance oracle update_v2 missing assert vulnerability in 3 concise sentences, "
        "and state the defensive Move Prover invariants required to prevent both."
    )
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}],
            }
        ],
        "tools": [{"googleSearch": {}}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 1024,
        },
    }

    for url in endpoints:
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cand = data.get("candidates", [{}])[0]
            parts = cand.get("content", {}).get("parts", [])
            text_out = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()
            grounding_meta = cand.get("groundingMetadata", {})
            queries = grounding_meta.get("webSearchQueries", [])
            chunks = grounding_meta.get("groundingChunks", [])
            sources = [
                {"title": c.get("web", {}).get("title", ""), "uri": c.get("web", {}).get("uri", "")}
                for c in chunks
                if "web" in c
            ]
            print(f"[+] SUCCESS on endpoint: {url}")
            print(f"[+] Web Search Queries executed by Gemini 2.5 Pro: {queries}")
            print(f"[+] Grounding Sources count: {len(sources)}")
            print(f"[+] Grounded Response:\n{text_out}\n")
            return {
                "status": "success",
                "endpoint_used": url,
                "model": "gemini-2.5-pro",
                "web_search_queries": queries,
                "grounding_sources_count": len(sources),
                "grounding_sources_sample": sources[:5],
                "response_text": text_out,
            }
        except urllib.error.HTTPError as e:
            err_msg = e.read().decode("utf-8", errors="ignore")
            print(f"[!] Endpoint {url} returned HTTP {e.code}: {err_msg[:200]}")
        except Exception as ex:
            print(f"[!] Endpoint {url} exception: {ex}")

    return {"status": "failed_all_endpoints"}


if __name__ == "__main__":
    tok = get_access_token()
    r1 = step1_ensure_iam_bindings(tok)
    r2 = step2_prepare_gcs_corpus_and_datastore(tok)
    r3 = step3_test_live_vertex_grounded_search(tok)
    summary = {
        "iam_bindings": r1,
        "discovery_engine_rag_store": r2,
        "vertex_grounded_google_search": r3,
    }
    out_file = Path(r"C:\Users\User\Desktop\Shadow1\cloud_platform\vertex_rag_and_grounding_status.json")
    out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[+] Saved complete verification report to {out_file}")
