"""Pyth exporter readback agrees with the orchestrator's feed-id shape."""

from scripts.monitoring.shadow_prometheus_exporter import _is_pyth_telemetry_usable


def _onchain(feed_ids):
    return {
        "status": "ONCHAIN_CHECKPOINT_341905794",
        "checkpoint": 341_905_794,
        "freshness_epoch_ms": 1794885283000,
        "hermes_ready_only": False,
        "feed_ids": feed_ids,
    }


def test_orchestrator_dict_values_are_feed_ids_not_keys():
    assert _is_pyth_telemetry_usable(_onchain({"SUI_USD": "0x801dbc2f"}))
    assert not _is_pyth_telemetry_usable(_onchain({"SUI_USD": ""}))
    assert not _is_pyth_telemetry_usable(_onchain({"SUI_USD": None}))


def test_legacy_list_and_malformed_feed_ids_fail_closed():
    assert _is_pyth_telemetry_usable(_onchain(["0x801dbc2f"]))
    for bad in ([], {}, "0x801dbc2f", 42, None, [0, None]):
        assert not _is_pyth_telemetry_usable(_onchain(bad))


def test_missing_freshness_or_checkpoint_cannot_be_reclassified_as_usable():
    sample = _onchain({"SUI_USD": "0x801dbc2f"})
    sample["freshness_epoch_ms"] = 0
    assert not _is_pyth_telemetry_usable(sample)
    sample["freshness_epoch_ms"] = 1794885283000
    sample["checkpoint"] = 341_905_793
    assert not _is_pyth_telemetry_usable(sample)
