"""Active-config value guards for the Ersin5 sync (PKG162-ERSIN5-ACTIVE-CONFIG-SYNC).

Authored 2026-12-29 by shadow-knowledge-engineer (dispatch: shadow-coordinator).
Additive guards ONLY -- no existing test was weakened or modified. The three
re-anchored SSOT suites still carry their pre-edit anchors (config sha/line pins
and config-derived capsule asserts pinned at 2026-12-29T15:07Z by
C-20261229-PKG162-ERSIN5-SSOT-SYNC, when config/azure-targets.json legitimately
still carried the ersin3 pair as documented there). Re-pinning those anchors is
the reanchor report owner's next round; this file adds the POST-edit guards.
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKIP_PATHS = (
    "/superseded_values_archive/",
    "/pkg162_merge_provenance/",
    "/pkg159_ersin3_worktree_sync_2026_12_28/",
    "/pkg162_current_topology_ssot_2026_12_29/",
    "/legacy_cloud_fabric_hk/",
    "/systemd_units/",
)


def _load(rel: str) -> dict:
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def _strings(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = path + "/" + str(k)
            if any(s in p for s in SKIP_PATHS):
                continue
            yield from _strings(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _strings(v, path + "/" + str(i))
    elif isinstance(obj, str):
        yield obj


def test_azure_targets_active_ersin5_scalars():
    az = _load("config/azure-targets.json")
    assert az["subscription_id"] == "f0378b3f-2882-43e9-97ee-c07cd45d0ae6"
    assert az["tenant_id"] == "fa8d125a-ecdd-4f88-abd4-377aa1a76090"
    assert az["resource_group"] == "rg-shadow-prod"
    assert az["region"] == "eastus2" and az["secondary_region"] == "eastus"
    # PKG171-T8-REANCHOR (2026-12-30): T8 verified_on/updated_at refresh.
    assert az["verified_on"] == "2026-12-30"
    # PKG171-T8-REANCHOR: status moved from STAGING to the measured PKG164 service-suite
    # state; the honest NO_FINAL_RELEASE gate stays asserted.
    assert "ERSIN5" in az["status"] and "NO_FINAL_RELEASE" in az["status"]


def test_azure_targets_vm1_ersin5():
    vm = _load("config/azure-targets.json")["vm"]
    assert vm["name"] == "shadow-vm1"
    assert vm["public_ip"] == "20.7.147.218"
    assert vm["private_ip"] == "10.41.1.4"
    assert vm["vm_id"] == "ac0cda72-b870-46dc-b8dc-f4306c36faee"
    assert vm["managed_identity"] == "ea33b952-1cd2-43ae-a7cd-fc4178c7a33c"
    assert vm["subscription_id"] == "f0378b3f-2882-43e9-97ee-c07cd45d0ae6"
    assert vm["region"] == "eastus2" and vm["sku"] == "Standard_E8bds_v6"
    assert vm["power_state"] == "running"
    assert "STAGING_ONLY" in vm["application_state"]
    assert vm["node_role"] == "azure_primary_multirole"
    assert vm["desired_role"] == "movy_only_primary"


def test_azure_targets_vm2_ersin5():
    hv = _load("config/azure-targets.json")["heavy_verifier_vm"]
    assert hv["name"] == "shadow-vm2"
    assert hv["public_ip"] == "20.84.49.17"
    assert hv["private_ip"] == "10.40.1.4"
    assert hv["vm_id"] == "ffd213ef-2df1-4871-9e7f-d099ac2e10ba"
    assert hv["managed_identity"] == "1ab1eb97-b6d7-453a-b0b7-4f22aff74510"
    assert hv["subscription_id"] == "f0378b3f-2882-43e9-97ee-c07cd45d0ae6"
    assert hv["region"] == "eastus" and hv["sku"] == "Standard_E8nds_v6"
    assert hv["power_state"] == "running"
    assert "STAGING_ONLY" in hv["application_state"]
    assert hv["node_role"] == "azure_heavy_verifier"
    assert hv["desired_role"] == "orthogonal_frameworks_graphs_zero_production_movy"
    assert hv["max_movy_fuzz_workers"] == 0


def test_azure_targets_fabric_ersin5_and_superseded_preserved():
    fab = _load("config/azure-targets.json")["memory_and_ai_fabric"]
    sfx = "chd3hcrbvel3u"
    assert fab["ai_search_service"] == "aisearchshadowhk" + sfx
    assert fab["cosmos_db_account"] == "cosmosshadowhk" + sfx
    assert fab["foundry_indexing_resource"] == "foundryshadowhk" + sfx
    assert fab["log_analytics_workspace"] == "log-shadow-hk-" + sfx
    assert fab["app_insights"] == "appi-shadow-hk-" + sfx
    assert fab["otlp_dce_url"] == "https://dce-shadow-hk-" + sfx + "-kyta.eastus-1.ingest.monitor.azure.com"
    assert "shadow-cloud-fabric-ersin5-20261229" in fab["cloud_fabric_deployment"]
    assert "Succeeded" in fab["cloud_fabric_deployment"]
    assert "NOT_CLAIMED_COMPLETE" in fab["dcr_rbac_law_status"]
    assert fab["foundry_llm_resource"] == "basarersin2-0756-resource"
    sup = fab["superseded_ersin3_fabric_2026_12_28"]
    assert sup["ai_search_service"] == "aisearchshadowhkobqlgs7bi4sf2"
    assert sup["cosmos_db_account"] == "cosmosshadowhkobqlgs7bi4sf2"
    assert "dated history" in sup["note"]


def test_azure_targets_old_ips_only_dated_history():
    az = _load("config/azure-targets.json")
    text = json.dumps(az)
    for old_ip in ("57.162.26.130", "135.222.208.253", "172.191.172.47", "20.121.136.17"):
        assert old_ip in text, "old IP must stay documented as dated history (no erasure): " + old_ip
    assert az["vm"]["public_ip"] != "57.162.26.130"
    assert az["heavy_verifier_vm"]["public_ip"] != "135.222.208.253"
    markers = ("stopped", "historical", "dated", "rollback", "superseded", "migration source",
               "frozen", "pre-migration", "per f-28", "deallocated", "not active", "ersin3")
    offenders = [
        s for s in _strings(az)
        if any(ip in s for ip in ("57.162.26.130", "135.222.208.253", "172.191.172.47", "20.121.136.17"))
        and not any(m in s.lower() for m in markers)
    ]
    assert not offenders, "old ersin3 IP as ACTIVE value: " + repr(offenders[:2])


def test_azure_targets_sync_block_honesty_and_pending():
    az = _load("config/azure-targets.json")
    blk = az["pkg162_ersin5_active_config_sync_2026_12_29"]
    assert blk["task_id"] == "PKG162-ERSIN5-ACTIVE-CONFIG-SYNC"
    assert blk["honesty"]["E2"] == 0 and blk["honesty"]["E3"] == 0
    assert blk["honesty"]["full_loop_accepted"] is False
    assert blk["honesty"]["mainnet_transactions"] == 0
    assert blk["honesty"]["prod_starts"] == 0
    joined = " ".join(blk["pending_readbacks"])
    assert "DCR" in joined and "DevOps agent" in joined and "ladybug_cpg_v27.lbug" in joined
    assert len(blk["superseded_values_archive"]) >= 80
    assert "runbook" in blk["gates"].lower()


def test_azure_targets_ado_agent_and_jetson_honesty():
    az = _load("config/azure-targets.json")
    # PKG162-ERSIN5-TELEMETRY-REANCHOR-FINAL + PKG165-T8 (2026-12-30): the CI agent is
    # ONLINE on the new VM2 (measured systemctl readback; the earlier
    # PREPARED_ON_VM2_REGISTRATION_PENDING status is superseded and dated).
    agent = az["memory_and_ai_fabric"]["azure_devops_agent"]
    assert "ONLINE" in agent
    assert "shadow-vm2-ersin5-ci" in agent
    assert "superseded" in agent
    ej = az["runtime_health"]["edge_jetson"]
    assert "status 255" in ej and "NOT reconfigured" in ej
    assert "57.162.26.130" in ej
    # Live OTLP/LAW telemetry verified E1; heartbeats stay honestly GitCommit=unknown.
    otlp = az["runtime_health"]["otlp_live_export"]
    assert "E1_HTTP204_LAW_VERIFIED" in otlp
    assert "GitCommit=unknown" in otlp


def test_environments_planes_ersin5():
    env = _load("config/environments.json")
    p1 = env["planes"]["PRODUCTION_AZURE_PRIMARY"]
    assert "20.7.147.218" in p1["host"] and "f0378b3f" in p1["host"]
    assert p1["vm_id"] == "ac0cda72-b870-46dc-b8dc-f4306c36faee"
    # PKG171-T8-REANCHOR: T8 reanchored the plane to the measured E1 service-suite state
    # (unit presence is E1, not role/throughput acceptance).
    assert "ERSIN5_RUNNING_PKG164_SERVICE_SUITE_20261230" in p1["operational_status"]
    # PKG162-ERSIN5-TELEMETRY-REANCHOR-FINAL: two active monitoring/OTLP units on both
    # VMs (coordinator-verified E1 2026-12-29); production units stay absent (staging only).
    assert p1["active_services_and_timers"] == [
        "shadow-prometheus-exporter.service",
        "shadow-otlp-acceptance.timer",
    ]
    assert "staging only" in p1["active_services_note"].lower()
    assert p1["historical_ersin3_services_and_timers"]
    f1 = p1["memory_and_ai_fabric"]
    assert f1["cosmos_db"] == "cosmosshadowhkchd3hcrbvel3u"
    assert f1["foundry_iq"] == "aisearchshadowhkchd3hcrbvel3u"
    assert f1["foundry_llm_resource"] == "basarersin2-0756-resource"
    p2 = env["planes"]["PRODUCTION_AZURE_SECONDARY"]
    assert "20.84.49.17" in p2["host"] and "f0378b3f" in p2["host"]
    assert p2["vm_id"] == "ffd213ef-2df1-4871-9e7f-d099ac2e10ba"
    assert "CANONICAL GRAPH WRITER" in p2["role"]
    assert "ZERO ALL Movy" in p2["role"]
    assert p2["active_services_and_timers"] == [
        "shadow-prometheus-exporter.service",
        "shadow-otlp-acceptance.timer",
    ]
    assert "graph-restore-20261229" in p2["graph_restore_staging_2026_12_29"]
    st = env["planes"]["STAGING_AZURE"]
    assert st["path"] == "/srv/shadow/staging/pkg162-ersin5-20261229/repo"
    assert "historical_ersin3" in json.dumps(st)


def test_environments_sync_block_and_untouched_dated_blocks():
    env = _load("config/environments.json")
    blk = env["pkg162_ersin5_active_config_sync_2026_12_29"]
    assert blk["task_id"] == "PKG162-ERSIN5-ACTIVE-CONFIG-SYNC"
    assert blk["honesty"]["E2"] == 0 and blk["honesty"]["E3"] == 0
    assert blk["honesty"]["full_loop_accepted"] is False
    assert "supersedes" in blk
    assert "pkg162_current_topology_ssot_2026_12_29" in env
    assert "pkg162_merge_provenance" in env
    ado = env["planes"]["GATE_AND_CI"]["ci_pipelines"]["azure_devops"]
    # PKG171-T8-REANCHOR: canonical ADO org is basarersin5 since the PKG-163/T8 sync.
    assert ado.startswith("https://dev.azure.com/basarersin5/shadow")
    # PKG162-ERSIN5-TELEMETRY-REANCHOR-FINAL + PKG165-T8 (2026-12-30): the ersin5 CI agent
    # is ONLINE on the new VM2; historical agents stay dated.
    assert "ONLINE" in ado
    assert "shadow-vm2-ersin5-ci" in ado
    assert "255" in env["planes"]["EDGE_JETSON_GPU"]["push_target_status_2026_12_29"]
