import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import storage

BUCKET_NAME = "shadow-511912-asi-arch-artifacts"
client = storage.Client(project="shadow-511912")
bucket = client.bucket(BUCKET_NAME)

files_to_sync = [
    (r"C:\Users\User\Desktop\Shadow1\README.md", "docs/README.md"),
    (r"C:\Users\User\Desktop\Shadow1\00-NAVIGATION-HUB.md", "docs/00-NAVIGATION-HUB.md"),
    (r"C:\Users\User\Desktop\Shadow1\00-NAVIGATION-HUB.md", "bootstrap/00-NAVIGATION-HUB.md"),
    (r"C:\Users\User\Desktop\Shadow1\WORKTREE_INDEX.json", "docs/WORKTREE_INDEX.json"),
    (r"C:\Users\User\Desktop\Shadow1\WORKTREE_INDEX.json", "bootstrap/WORKTREE_INDEX.json"),
    (r"C:\Users\User\Desktop\Shadow1\00-MASTER-ARCHITECTURE-PLAN.md", "docs/00-MASTER-ARCHITECTURE-PLAN.md"),
    (r"C:\Users\User\Desktop\Shadow1\00-MASTER-ARCHITECTURE-PLAN.md", "bootstrap/00-MASTER-ARCHITECTURE-PLAN.md"),
    (r"C:\Users\User\Desktop\Shadow1\GEMINI.md", "docs/GEMINI.md"),
    (r"C:\Users\User\Desktop\Shadow1\AGENTS.md", "docs/AGENTS.md"),
    (r"C:\Users\User\Desktop\Shadow1\.agents\rules\00-shadow-workspace-brain.md", "docs/00-shadow-workspace-brain.md"),
    (r"C:\Users\User\Desktop\Shadow1\docs\01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md", "docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md"),
    (r"C:\Users\User\Desktop\Shadow1\docs\02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md", "docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md"),
    (r"C:\Users\User\Desktop\Shadow1\docs\03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md", "docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md"),
    (r"C:\Users\User\Desktop\Shadow1\docs\04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md", "docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md"),
    (r"C:\Users\User\Desktop\Shadow1\docs\05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md", "docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md"),
    (r"C:\Users\User\Desktop\Shadow1\docs\OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md", "docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md"),
    (r"C:\Users\User\Desktop\Shadow1\cloud_platform\UNIVERSAL_SWARM_REGISTRY.json", "docs/UNIVERSAL_SWARM_REGISTRY.json"),
    (r"C:\Users\User\Desktop\Shadow1\cloud_platform\UNIVERSAL_SWARM_REGISTRY.json", "bootstrap/UNIVERSAL_SWARM_REGISTRY.json"),
]

for local_path, gcs_dest in files_to_sync:
    blob = bucket.blob(gcs_dest)
    blob.upload_from_filename(local_path)
    print(f"[+] Uploaded {local_path} -> gs://{BUCKET_NAME}/{gcs_dest} ({blob.size:,} bytes)")

print("\n[+] All artifacts successfully synchronized to GCS!")
