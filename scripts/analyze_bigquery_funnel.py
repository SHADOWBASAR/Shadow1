import json
import sys
from pathlib import Path
from typing import Any, Optional, Tuple

from google.cloud import bigquery
from google.oauth2 import credentials as oauth2_creds

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from sui_audit_workflow.gcp_cloud_bridge import (  # noqa: E402
    load_gcp_targets_config,
    resolve_gcp_access_token,
)


def resolve_project_id_from_gcp_targets(explicit_project_id: Optional[str] = None) -> str:
    """Resolve canonical project_id (`project-6edb9a2f-24f9-4dec-a8c`) from `config/gcp-targets.json`."""
    if explicit_project_id and str(explicit_project_id).strip():
        return str(explicit_project_id).strip()
    cfg = load_gcp_targets_config()
    runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    return str(cfg.get("project_id") or runtime.get("project_id") or "project-6edb9a2f-24f9-4dec-a8c").strip() or "project-6edb9a2f-24f9-4dec-a8c"


def create_bigquery_client(
    project_id: Optional[str] = None,
    location: Optional[str] = None,
) -> Tuple[Optional[bigquery.Client], dict[str, Any]]:
    """Build an explicit-project BigQuery client, returning structured diagnostics on credential/account mismatch."""
    cfg = load_gcp_targets_config()
    runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    accounts = cfg.get("accounts") if isinstance(cfg.get("accounts"), dict) else {}
    resolved_project = resolve_project_id_from_gcp_targets(project_id)
    resolved_location = str(location or cfg.get("region") or "europe-west3").strip() or "europe-west3"
    expected_account = str(
        runtime.get("account") or accounts.get("project_current_owner") or "silaeren2018@protonmail.com"
    ).strip()

    token = resolve_gcp_access_token()
    if token:
        try:
            client = bigquery.Client(
                project=resolved_project,
                credentials=oauth2_creds.Credentials(token),
                location=resolved_location,
            )
            return client, {
                "status": "ready",
                "auth_mode": "oauth_access_token",
                "project_id": resolved_project,
                "location": resolved_location,
            }
        except Exception as exc:
            return None, {
                "status": "credential_error",
                "project_id": resolved_project,
                "expected_project": resolved_project,
                "expected_account": expected_account,
                "error": f"{exc.__class__.__name__}: {exc}",
            }

    try:
        import google.auth

        creds, detected_project = google.auth.default()
        quota_proj = getattr(creds, "quota_project_id", None) or detected_project
        acct = getattr(creds, "service_account_email", None)
        if quota_proj and quota_proj != resolved_project:
            return None, {
                "status": "credential_project_mismatch",
                "project_id": resolved_project,
                "expected_project": resolved_project,
                "expected_account": expected_account,
                "detected_project": quota_proj,
                "detected_account": acct,
                "error": (
                    f"ADC project mismatch: detected '{quota_proj}', expected '{resolved_project}' "
                    f"(account '{expected_account}')."
                ),
            }
        if acct and expected_account and acct != expected_account and not acct.endswith("@developer.gserviceaccount.com"):
            return None, {
                "status": "credential_account_mismatch",
                "project_id": resolved_project,
                "expected_project": resolved_project,
                "expected_account": expected_account,
                "detected_project": quota_proj,
                "detected_account": acct,
                "error": (
                    f"ADC account mismatch: active '{acct}' != expected '{expected_account}' "
                    f"for project '{resolved_project}'."
                ),
            }
        client = bigquery.Client(project=resolved_project, location=resolved_location)
        return client, {
            "status": "ready",
            "auth_mode": "adc",
            "project_id": resolved_project,
            "location": resolved_location,
        }
    except Exception as exc:
        return None, {
            "status": "credential_error",
            "project_id": resolved_project,
            "expected_project": resolved_project,
            "expected_account": expected_account,
            "error": (
                f"Failed to initialize BigQuery client for '{resolved_project}' "
                f"({expected_account}): {exc.__class__.__name__}: {exc}"
            ),
        }


def run_funnel_analysis(
    project_id: Optional[str] = None,
    dataset_id: str = "shadow_asi_arch",
    location: Optional[str] = None,
) -> dict[str, Any]:
    client, diag = create_bigquery_client(project_id=project_id, location=location)
    if client is None:
        print(json.dumps(diag, indent=2))
        return diag

    resolved_project = diag["project_id"]
    queries = {
        "count_eval_space": f"SELECT count(*) as cnt FROM `{resolved_project}.{dataset_id}.function_defect_eval_space`",
        "count_bqai_discovery": f"SELECT count(*) as cnt FROM `{resolved_project}.{dataset_id}.autonomous_bqai_discovery_findings`",
        "count_verified_invariants": f"SELECT count(*) as cnt FROM `{resolved_project}.{dataset_id}.verified_invariants`",
    }

    results: dict[str, Any] = {}
    for name, q in queries.items():
        try:
            job = client.query(q)
            row = list(job.result())[0]
            results[name] = row["cnt"]
            print(f"{name}: {row['cnt']}")
        except Exception as e:
            results[name] = str(e)
            print(f"{name} error: {e}")

    # Check schema and samples from autonomous_bqai_discovery_findings
    try:
        q_sample = f"SELECT * FROM `{resolved_project}.{dataset_id}.autonomous_bqai_discovery_findings` LIMIT 3"
        job = client.query(q_sample)
        rows = [dict(r) for r in job.result()]
        print("\nSample autonomous_bqai_discovery_findings:")
        for r in rows:
            print(json.dumps(r, default=str)[:200] + "...")
    except Exception as e:
        print("Error fetching sample bqai findings:", e)

    # Check schema and samples from verified_invariants
    try:
        q_sample = f"SELECT * FROM `{resolved_project}.{dataset_id}.verified_invariants` LIMIT 3"
        job = client.query(q_sample)
        rows = [dict(r) for r in job.result()]
        print("\nSample verified_invariants:")
        for r in rows:
            print(json.dumps(r, default=str)[:200] + "...")
    except Exception as e:
        print("Error fetching sample verified invariants:", e)

    return {"status": "ok", "project_id": resolved_project, "counts": results}


if __name__ == "__main__":
    run_funnel_analysis()
