"""A rejected monitoring snapshot must not contaminate its fallback."""
import json
import tempfile
import unittest
from pathlib import Path

from scripts.monitoring.shadow_prometheus_exporter import get_gate_rejection_metrics


class SummaryFallbackIsolation(unittest.TestCase):
    def test_unreadable_count_discards_entire_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            bad, good = (Path(directory) / name for name in ('primary.json', 'fallback.json'))
            bad.write_text(json.dumps({'rejected_by_rule': {'TEST_REASON': 4, 'INVALID': 'n/a'}}), encoding='utf-8')
            good.write_text(json.dumps({'rejected_by_rule': {'TEST_REASON': 2}}), encoding='utf-8')
            expected = get_gate_rejection_metrics([good], [])
            self.assertEqual(sum(expected.values()), 2)
            self.assertEqual(get_gate_rejection_metrics([bad, good], []), expected)
