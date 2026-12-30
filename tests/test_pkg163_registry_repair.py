"""PKG-163: VM1 Sui-Mainnet-Live-Registry repair regression tests (2026-12-29).

Grounding chain (E1, read-only, 0 Mainnet-TX):
* Fork gRPC GetObject @ 127.0.0.1:9002, CP 341905794 (warmup-probe.json):
  all 10 NOT_FOUND catalog IDs are absent at the pinned checkpoint; the live
  Haedal Staking Pool object has type <HAEDAL_LIVE>::staking::Staking.
* Live Mainnet GraphQL (graphql.mainnet.sui.io, read-only, 2026-12-29):
  the same 10 IDs are absent; HAEDAL_LIVE / NEMO_LIVE and the FlowX/Volo twins
  are live packages; the Nemo market-state shared object is typed
  <NEMO_LIVE>::registry::Registry.
* Repo contracts: scripts/movy_dual_solver_sync_orchestrator.py
  (VERIFIED_ONCHAINS, HAEDAL_LST_PACKAGE_ID, _UNRESOLVED_ONCHAIN_PACKAGES).

Deterministic offline tests: no network, no VM, no transactions.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = REPO_ROOT / "data" / "knowledge" / "sui_mainnet_live_registry.json"
REPORT_PATH = REPO_ROOT / "docs" / "reports" / "2026-12-29-pkg163-vm1-registry-repair.json"

HAEDAL_STALE = "0xbfd4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3"
HAEDAL_LIVE = "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d"
HAEDAL_POOL = "0x47b224762220393057ebf4f70501b6e657c3e56684737568439a04f80849b2ca"
KIOSK_RULES_LIVE = "0xdfb4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3"
NEMO_STALE = "0xbde4ba4c2e274a60ce15c1c0f9a94249be9dbfa5516361e7076364899b82f922"
NEMO_LIVE = "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a"
NEMO_LIVE_MODULES = ["current_version", "mmt_adapter", "price_source", "pyth_adapter", "registry", "version"]
NEMO_MARKET_STATE = "0x6f8c395de3f250e08c01a25500c185d74cb182002d76750189c7e20a514befa8"

UNRESOLVED_PACKAGE_IDS = {
    "0xaf8cd5edc19c4512d40c83e16d2bd36fa060c39549692e0b2361f71a6fdd7f7b": "Aftermath_Router",
    "0x04434670944a47697d71058fe0161fa98233742d4036a74faac01e59e20b6799": "Pyth_Oracle",
}
UNRESOLVED_OBJECT_IDS = {}
PROVEN_PACKAGE_IDS = {
    "Turbos_CLMM": "0xae5f1ee07d2cf253935276a89be47d3965786174e1241b3419e7fb44f118acab",
    "Supra": "0x5d8fbbf6f908a4af8c6d072669a462d53e03eb3c1d863bd0359dc818c69ea706",
    "Supra_Dora": "0xc7abe17a209fcab08e2d7d939cf3df11f5b80cf03d10b50893f38df12fdebb07",
    "Switchboard_Oracle": "0x846e4d912db89d9db299db0cc7f56f281846ce058fb336ba76e39927836da0ac",
    "Haedal_LST": "0x0a47803bb2865251debb87b43f4b224073f318416926cde00b872279b180237e",
    "Volo_Pool": "0x68d22cf8bdbcd11ecba1e094922873e4080d4d11133e2443fddda0bfd11dae20",
    "Typus": "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",
}
PROVEN_OBJECT_IDS = {
    "Volo Native Staking Pool": "0x7fa2faa111b8c65bea48a23049bfd81ca8f971a262d981dcd9a17c3825cb5baf",
    "Bucket Protocol Core": "0x9e3dab13212b27f5434416939db5dec6a319d15b89a84fd074d03ece6350d3df",
}


@pytest.fixture(scope="module")
def registry() -> dict:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def _package(registry: dict, protocol: str) -> dict:
    matches = [p for p in registry["packages"] if p.get("protocol") == protocol]
    assert len(matches) == 1, f"expected exactly one {protocol} package entry"
    return matches[0]


def _shared_object(registry: dict, name: str) -> dict:
    matches = [o for o in registry["shared_objects"] if o.get("name") == name]
    assert len(matches) == 1, f"expected exactly one {name} shared object"
    return matches[0]


def test_haedal_package_entry_repaired(registry: dict) -> None:
    entry = _package(registry, "Haedal")
    assert entry["package_id"] == HAEDAL_LIVE
    assert entry["version"] == 1
    assert {"staking", "hasui"}.issubset(set(entry["module_names"]))


def test_haedal_staking_pool_type_tag_repaired(registry: dict) -> None:
    obj = _shared_object(registry, "Haedal Staking Pool")
    assert obj["object_id"] == HAEDAL_POOL
    assert obj["type_tag"] == f"{HAEDAL_LIVE}::staking::Staking"


def test_nemo_package_entry_repaired(registry: dict) -> None:
    entry = _package(registry, "Nemo")
    assert entry["package_id"] == NEMO_LIVE
    assert entry["version"] == 1
    assert entry["modules_count"] == len(NEMO_LIVE_MODULES)
    assert entry["module_names"] == NEMO_LIVE_MODULES


def test_stale_ids_removed_from_registry() -> None:
    text = REGISTRY_PATH.read_text(encoding="utf-8")
    assert HAEDAL_STALE not in text
    assert NEMO_STALE not in text
    for stale in (
        "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
        "0x506a6f14a5659a4a3f15b79f8b5f58c0a91a9c911678f5c79e0c1b4717a5f321",
        "0x683eaec99e691456a6ef4e0a618f0898516d29ea7301c1808603c40fa9329705",
        "0x42f2b380fb359a1cb1f391b48b1115bbef1593c20c027bb309df5ff17b960b73",
        "0x3f5c71a3962b3a0c4f34608c3ec47abf1f8b868e82a87bc8a4b64be6503c8038",
        "0xba153169476e8c311496226182e0d868dc9581b104677a2f8cdc491b6f809135",
        "0x9e06196b4d3e3f5b20008360b3d7a0c1b4713a40a9c33b419b4c6f59e0d12a7e",
    ):
        assert stale not in text, f"stale residual ID re-entered registry: {stale}"


def test_kiosk_rules_twin_untouched(registry: dict) -> None:
    entry = _package(registry, "Kiosk_Rules")
    assert entry["package_id"] == KIOSK_RULES_LIVE
    assert "kiosk_lock_rule" in entry["module_names"]


def test_unresolved_ids_remain_unchanged(registry: dict) -> None:
    pkg_ids = {p["package_id"] for p in registry["packages"]}
    obj_ids = {o["object_id"] for o in registry["shared_objects"]}
    for stale_id, label in UNRESOLVED_PACKAGE_IDS.items():
        assert stale_id in pkg_ids, f"{label} must stay documented (no invented replacement)"
    for stale_id, label in UNRESOLVED_OBJECT_IDS.items():
        assert stale_id in obj_ids, f"{label} must stay documented (no invented replacement)"


@pytest.mark.parametrize("protocol,expected_id", sorted(PROVEN_PACKAGE_IDS.items()))
def test_proven_package_corrections(registry: dict, protocol: str, expected_id: str) -> None:
    entry = _package(registry, protocol)
    assert entry["package_id"] == expected_id


def test_proven_shared_object_corrections(registry: dict) -> None:
    volo = _shared_object(registry, "Volo Native Staking Pool")
    assert volo["object_id"] == PROVEN_OBJECT_IDS["Volo Native Staking Pool"]
    assert volo["initial_shared_version"] == 34377055
    bucket = _shared_object(registry, "Bucket Protocol Core")
    assert bucket["object_id"] == PROVEN_OBJECT_IDS["Bucket Protocol Core"]
    assert bucket["initial_shared_version"] == 6365975


def test_atomic_typus_supra_dora_collision_is_avoided(registry: dict) -> None:
    typus = _package(registry, "Typus")
    supra_dora = _package(registry, "Supra_Dora")
    assert typus["package_id"] != supra_dora["package_id"]
    assert typus["package_id"] == PROVEN_PACKAGE_IDS["Typus"]
    assert supra_dora["package_id"] == PROVEN_PACKAGE_IDS["Supra_Dora"]
    assert typus["modules_count"] == 7
    assert "typus_dov_single" in typus["module_names"]
    assert "SupraSValueFeed" not in typus["module_names"]
    assert supra_dora["modules_count"] == 2
    assert supra_dora["module_names"] == ["SupraSValueFeed", "price_data_pull"]


def test_registry_counts_unchanged(registry: dict) -> None:
    assert registry["total_packages"] == 42 == len(registry["packages"])
    assert registry["total_shared_objects"] == 22 == len(registry["shared_objects"])
    assert registry["total_exposed_functions"] == 221 == len(registry["functions"])


def test_system_state_0x5_entry_unchanged(registry: dict) -> None:
    obj = _shared_object(registry, "Sui System State")
    assert obj["object_id"] == "0x5"
    assert obj["type_tag"].startswith("0x0000000000000000000000000000000000000000000000000000000000000003")
    assert obj["type_tag"].endswith("::sui_system::SuiSystemState")


def test_corrected_ids_are_repo_verified() -> None:
    from scripts import movy_dual_solver_sync_orchestrator as orchestrator

    assert HAEDAL_LIVE in orchestrator.VERIFIED_ONCHAINS
    assert NEMO_LIVE in orchestrator.VERIFIED_ONCHAINS
    assert orchestrator.HAEDAL_LST_PACKAGE_ID == HAEDAL_LIVE
    assert HAEDAL_LIVE not in orchestrator._UNRESOLVED_ONCHAIN_PACKAGES
    assert NEMO_LIVE not in orchestrator._UNRESOLVED_ONCHAIN_PACKAGES
    assert PROVEN_PACKAGE_IDS["Turbos_CLMM"] in orchestrator.VERIFIED_ONCHAINS
    assert PROVEN_PACKAGE_IDS["Supra"] in orchestrator.VERIFIED_ONCHAINS
    assert PROVEN_PACKAGE_IDS["Switchboard_Oracle"] in orchestrator.VERIFIED_ONCHAINS
    assert PROVEN_PACKAGE_IDS["Haedal_LST"] in orchestrator.VERIFIED_ONCHAINS
    assert PROVEN_PACKAGE_IDS["Volo_Pool"] in orchestrator.VERIFIED_ONCHAINS
    assert "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302" not in orchestrator._UNRESOLVED_ONCHAIN_PACKAGES
    bucket_object = orchestrator.CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET["bucket"][0]
    assert bucket_object["object_id"] == PROVEN_OBJECT_IDS["Bucket Protocol Core"]
    assert bucket_object["initial_shared_version"] == 6365975
    nemo_object = orchestrator.CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET["nemo"][0]
    assert nemo_object["object_id"] == NEMO_MARKET_STATE
    assert nemo_object["package_id"] == NEMO_LIVE
    assert nemo_object["type_tag"] == f"{NEMO_LIVE}::registry::Registry"
    haedal_object = orchestrator.CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET["haedal"][0]
    assert haedal_object["object_id"] == HAEDAL_POOL
    assert haedal_object["package_id"] == HAEDAL_LIVE
    assert haedal_object["type_tag"] == f"{HAEDAL_LIVE}::staking::Staking"


def test_seeder_normalizes_short_system_ids() -> None:
    from scripts.ops import seed_local_parallax_fork_and_master_env as seeder

    assert seeder._normalize_object_id("0x5") == "0x" + "0" * 63 + "5"
    assert seeder._normalize_object_id("0x6") == "0x" + "0" * 63 + "6"


def test_seeder_hydration_command_carries_repaired_ids() -> None:
    from scripts.ops import seed_local_parallax_fork_and_master_env as seeder

    command = seeder.build_local_grpc_hydration_command(
        output_dir=Path("pkg163_repair_probe"),
        rpc_endpoint="http://127.0.0.1:9002",
        checkpoint=341905794,
        package_ids=[HAEDAL_LIVE, NEMO_LIVE],
        object_ids=["0x5", "0x6", HAEDAL_POOL, NEMO_MARKET_STATE],
        time_limit_seconds=5,
    )
    assert "--checkpoint" in command
    assert "-c" not in command
    joined = " ".join(command)
    assert HAEDAL_LIVE in joined and NEMO_LIVE in joined
    assert "0x" + "0" * 63 + "5" in joined
    assert "0x" + "0" * 63 + "6" in joined
    assert HAEDAL_POOL in joined and NEMO_MARKET_STATE in joined
    assert "--exclude-packages" in command
    assert "0x1,0x2,0x3" in command


def test_report_matches_registry_repair() -> None:
    assert REPORT_PATH.is_file(), "repair report must exist"
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    fixes = {f["entry"]: f for f in report["fixed_entries"]}
    assert fixes["packages.Haedal"]["new_id"] == HAEDAL_LIVE
    assert fixes["packages.Nemo"]["new_id"] == NEMO_LIVE
    assert fixes["shared_objects.Haedal Staking Pool.type_tag"]["new_id"] == f"{HAEDAL_LIVE}::staking::Staking"
    unresolved_ids = {u["id"] for u in report["unresolved"]}
    for stale_id in UNRESOLVED_PACKAGE_IDS:
        assert stale_id in unresolved_ids
    for stale_id in UNRESOLVED_OBJECT_IDS:
        assert stale_id in unresolved_ids
    assert report["guards"]["mainnet_transaction_count"] == 0
