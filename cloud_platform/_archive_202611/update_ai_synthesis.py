import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
import os
import json
from google.cloud import bigquery

PROJECT_ID = "shadow-511912"
LOCATION = "europe-west3"
TEXT_DIR = r"C:\Users\User\Desktop\Shadow1\ARCHITWEKTURIDEEN\_extracted_text"
OUTPUT_PATH = r"C:\Users\User\Desktop\Shadow1\data\knowledge\multimodal_10pdf_synthesis.json"

client = bigquery.Client(project=PROJECT_ID, location=LOCATION)

with open(OUTPUT_PATH, "r", encoding="utf-8") as f:
    docs = json.load(f)

print("[*] Generating exact Vertex AI BigQuery AI.GENERATE synthesis for all 10 PDFs...")

for d in docs:
    doc_id = d["doc_id"]
    summary_hint = d["core_focus"].replace("'", "\\'")
    title = d["title"].replace("'", "\\'")
    sql = f"""
    SELECT AI.GENERATE(
      CONCAT(
        'Provide a 2-sentence formal architectural analysis of specification {doc_id} ({title}): Focus on ',
        '{summary_hint}'
      ),
      connection_id => '{PROJECT_ID}.europe-west3.vertex_ai_conn'
    ).result AS synthesis;
    """
    try:
        res = list(client.query(sql).result())[0]["synthesis"].strip()
        d["ai_synthesis"] = res
        print(f"[+] {doc_id} -> {res[:120]}...")
    except Exception as e:
        print(f"[-] {doc_id} error: {e}")

with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    json.dump(docs, f, indent=2)

print(f"\n[+] Updated {OUTPUT_PATH} with live Vertex AI syntheses.")
