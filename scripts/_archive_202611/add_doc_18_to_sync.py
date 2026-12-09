with open('scripts/sync_cluster_docs_and_all_bounties.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = 'DOCS_TO_SYNC = [\n    "docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md",'
replacement = 'DOCS_TO_SYNC = [\n    "docs/18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md",\n    "docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md",'

new_text = text.replace(target, replacement, 1)

with open('scripts/sync_cluster_docs_and_all_bounties.py', 'w', encoding='utf-8') as f:
    f.write(new_text)

print("scripts/sync_cluster_docs_and_all_bounties.py updated.")

