"""Tests for external CI trigger input validation."""

import unittest
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ops import trigger_integrations


class CIIntegrationTests(unittest.TestCase):
    def test_azure_trigger_requires_expected_org_host_and_ids(self):
        with self.assertRaisesRegex(ValueError, "ADO_ORG_URL"):
            trigger_integrations.trigger_azure(
                {
                    "ADO_ORG_URL": "https://example.test/attacker",
                    "ADO_PROJECT": "shadow",
                    "ADO_PIPELINE_ID": "10",
                    "ADO_PAT": "unused",
                }
            )
        with self.assertRaisesRegex(ValueError, "ADO_PIPELINE_ID and ADO_PAT"):
            trigger_integrations.trigger_azure(
                {
                    "ADO_ORG_URL": "https://dev.azure.com/shadowfuck",
                    "ADO_PROJECT": "shadow",
                    "ADO_PIPELINE_ID": "",
                    "ADO_PAT": "",
                }
            )

    def test_azure_trigger_sends_a_main_branch_run_without_logging_the_pat(self):
        test_pat = "sample" + "-pipeline-token"
        with patch.object(trigger_integrations, "_post", return_value=200) as post:
            status = trigger_integrations.trigger_azure(
                {
                    "ADO_ORG_URL": "https://dev.azure.com/shadowfuck",
                    "ADO_PROJECT": "shadow",
                    "ADO_PIPELINE_ID": "42",
                    "ADO_PAT": test_pat,
                }
            )
        self.assertEqual(status, 200)
        self.assertIn("/shadow/_apis/pipelines/42/runs", post.call_args.args[0])
        self.assertNotIn(test_pat, post.call_args.args[0])
        self.assertIn("Authorization", post.call_args.args[2])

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
