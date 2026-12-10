"""Diagnostics and verification checks for IDrive MCP."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .auth import summarize_auth_state
from .bridge import probe_stdio_server
from .constants import (
    DEFAULT_MCP_AUTH_DIR,
    IDRIVE_AUTH_METADATA_URL,
    IDRIVE_MCP_URL,
    IDRIVE_PROTECTED_RESOURCE_URL,
)
from .provisioner import audit_runtimes


def check_http_discovery(timeout_s: float = 10.0) -> dict[str, Any]:
    """Verify IDrive MCP unauthenticated 401 challenge and OAuth metadata endpoints."""
    report: dict[str, Any] = {}

    # 1. MCP endpoint should respond 401 with WWW-Authenticate resource_metadata
    req = urllib.request.Request(IDRIVE_MCP_URL, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            report["mcp_endpoint"] = {"status": resp.status, "www_authenticate": resp.headers.get("www-authenticate")}
    except urllib.error.HTTPError as err:
        report["mcp_endpoint"] = {
            "status": err.code,
            "www_authenticate": err.headers.get("www-authenticate"),
        }
    except Exception as exc:
        report["mcp_endpoint"] = {"error": str(exc)}

    # 2. Protected resource & authorization server metadata
    for key, url in [
        ("protected_resource", IDRIVE_PROTECTED_RESOURCE_URL),
        ("authorization_server", IDRIVE_AUTH_METADATA_URL),
    ]:
        try:
            with urllib.request.urlopen(url, timeout=timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                report[key] = {
                    "status": resp.status,
                    "issuer": body.get("issuer"),
                    "scopes_supported": body.get("scopes_supported"),
                    "authorization_servers": body.get("authorization_servers"),
                }
        except Exception as exc:
            report[key] = {"error": str(exc)}

    return report


def run_doctor(
    home: Path | None = None,
    workspace_root: Path | None = None,
    auth_dir: Path = DEFAULT_MCP_AUTH_DIR,
    live: bool = False,
    live_call: bool = False,
) -> dict[str, Any]:
    """Run full non-secret diagnostics for IDrive MCP."""
    result: dict[str, Any] = {
        "discovery": check_http_discovery(),
        "auth": summarize_auth_state(auth_dir=auth_dir),
        "runtimes": audit_runtimes(home=home, workspace_root=workspace_root),
    }
    if live:
        result["live_stdio"] = probe_stdio_server(
            auth_dir=auth_dir,
            call_device_list=live_call,
        )
    return result
