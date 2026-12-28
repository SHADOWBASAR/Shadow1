"""Tests for external CI trigger input validation."""

import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ops import trigger_integrations


class CIIntegrationTests(unittest.TestCase):
    def test_gitlab_trigger_requires_project_and_token(self):
        with self.assertRaisesRegex(ValueError, "GITLAB_PROJECT_ID"):
            trigger_integrations.trigger_gitlab(
                {"GITLAB_PROJECT_ID": "../other", "GITLAB_PIPELINE_TRIGGER_TOKEN": "unused"}
            )

    def test_slack_requires_slack_webhook_host(self):
        with self.assertRaisesRegex(ValueError, "Slack incoming webhook"):
            trigger_integrations.notify_slack(
                {"SLACK_WEBHOOK_URL": "https://example.test/services/fake"}
            )


if __name__ == "__main__":
    unittest.main()
