"""Trigger configured CI/CD services without exposing credentials in logs."""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Mapping


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _post(
    url: str,
    body: bytes,
    headers: dict[str, str],
    *,
    expected_response: bytes | None = None,
) -> int:
    request = urllib.request.Request(url, data=body, method="POST", headers=headers)
    opener = urllib.request.build_opener(NoRedirectHandler())
    try:
        with opener.open(request, timeout=30) as response:
            response_body = response.read()
            if expected_response is not None and response_body.strip() != expected_response:
                raise RuntimeError("External integration returned an unexpected response")
            return response.status
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"CI integration returned HTTP {error.code}") from None


def trigger_gitlab(env: Mapping[str, str] = os.environ) -> int:
    api_url = env.get("GITLAB_API_URL", "https://gitlab.com/api/v4").strip().rstrip("/")
    project_id = env.get("GITLAB_PROJECT_ID", "").strip()
    token = env.get("GITLAB_PIPELINE_TRIGGER_TOKEN", "").strip()
    parsed = urllib.parse.urlsplit(api_url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "gitlab.com"
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("GITLAB_API_URL must use the trusted gitlab.com HTTPS API")
    if not project_id.isdigit() or not token:
        raise ValueError("GITLAB_PROJECT_ID and GITLAB_PIPELINE_TRIGGER_TOKEN are required")
    url = f"{api_url}/projects/{project_id}/trigger/pipeline"
    body = urllib.parse.urlencode({"token": token, "ref": "main"}).encode("utf-8")
    return _post(url, body, {"Content-Type": "application/x-www-form-urlencoded"})


def notify_slack(env: Mapping[str, str] = os.environ) -> int:
    webhook = env.get("SLACK_WEBHOOK_URL", "").strip()
    parsed = urllib.parse.urlsplit(webhook)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "hooks.slack.com"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
        or not parsed.path.startswith("/services/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("SLACK_WEBHOOK_URL must be a Slack incoming webhook URL")
    repository = env.get("GITHUB_REPOSITORY", "SHADOWBASAR/Shadow1")
    commit = env.get("GITHUB_SHA", "unknown")[:12]
    run_url = (
        f"{env.get('GITHUB_SERVER_URL', 'https://github.com')}/{repository}/actions/runs/"
        f"{env.get('GITHUB_RUN_ID', '')}"
    )
    status = env.get("JOB_STATUS", "unknown")
    payload = json.dumps(
        {"text": f"SHADOW integration workflow {status}: {repository} @ `{commit}`\n{run_url}"}
    ).encode("utf-8")
    return _post(
        webhook,
        payload,
        {"Content-Type": "application/json"},
        expected_response=b"ok",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=("gitlab", "slack"))
    service = parser.parse_args().service
    status = {
        "gitlab": trigger_gitlab,
        "slack": notify_slack,
    }[service]()
    print(json.dumps({"service": service, "http_status": status}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
