"""Bind a reviewed, version-pinned SHADOW Toolbox to an existing Hosted Agent."""

import os
import re


_PROJECT = r"https://[A-Za-z0-9-]+\.services\.ai\.azure\.com/api/projects/[A-Za-z0-9_.-]+"
_PROFILES = {"dev", "staging", "prod-ro"}


def hosted_toolbox(credential):
    """Build the tool for the hosted agent's request-owned ManagedIdentityCredential."""
    profile = os.environ.get("SHADOW_FOUNDRY_PROFILE")
    if profile not in _PROFILES:
        raise ValueError("SHADOW_FOUNDRY_PROFILE must be dev, staging or prod-ro.")
    project = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "")
    if not re.fullmatch(_PROJECT, project):
        raise ValueError("FOUNDRY_PROJECT_ENDPOINT must identify the hosted agent's Foundry project.")
    endpoint = os.environ.get("TOOLBOX_ENDPOINT", "")
    prefix = f"{project}/toolboxes/foundry-toolbox-{profile}/versions/"
    if not re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_-]+/mcp\?api-version=v1", endpoint):
        raise ValueError("TOOLBOX_ENDPOINT must pin the selected profile and project to a toolbox version.")

    from agent_framework.foundry import FoundryToolbox

    return FoundryToolbox(credential, url=endpoint)
