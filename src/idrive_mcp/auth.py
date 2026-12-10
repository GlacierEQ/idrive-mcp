"""OAuth token inspection and Keychain <-> mcp-remote synchronization.

All functions avoid printing or returning raw secret token values in diagnostics.
Files written under ~/.mcp-auth/mcp-remote-v1/ are created with mode 0600.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from .constants import (
    CODEX_IDRIVE_ACCOUNT_PREFIX,
    CODEX_KEYCHAIN_ACCOUNT_FALLBACK,
    CODEX_KEYCHAIN_SERVICE,
    DEFAULT_MCP_AUTH_DIR,
    IDRIVE_AUTH_SERVER_URL,
    IDRIVE_MCP_URL,
    IDRIVE_SCOPES,
    mcp_remote_default_port,
    mcp_remote_url_hash,
)


def atomic_write_json(path: Path, data: Any, mode: int = 0o644) -> None:
    """Write JSON atomically via temp file + rename with explicit file permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(str(tmp_path), flags, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def read_json_safe(path: Path) -> dict[str, Any] | None:
    """Read a JSON object from disk, returning None if absent or malformed."""
    if not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None
    except (OSError, ValueError):
        return None


def _discover_codex_keychain_account() -> str:
    """Find the Codex MCP Keychain account name for IDrive if present."""
    if sys.platform != "darwin":
        return CODEX_KEYCHAIN_ACCOUNT_FALLBACK
    try:
        proc = subprocess.run(
            ["security", "find-generic-password", "-s", CODEX_KEYCHAIN_SERVICE],
            capture_output=True,
            text=True,
            timeout=5,
        )
        for line in proc.stdout.splitlines():
            if '"acct"<blob>="' in line and CODEX_IDRIVE_ACCOUNT_PREFIX in line:
                start = line.find('"acct"<blob>="') + len('"acct"<blob>="')
                end = line.find('"', start)
                if end > start:
                    return line[start:end]
    except (OSError, subprocess.SubprocessError):
        pass
    return CODEX_KEYCHAIN_ACCOUNT_FALLBACK


def read_codex_keychain_credential(account: str | None = None) -> dict[str, Any] | None:
    """Read Codex's stored IDrive OAuth credential JSON from macOS Keychain."""
    if sys.platform != "darwin":
        return None
    acct = account or _discover_codex_keychain_account()
    try:
        proc = subprocess.run(
            [
                "security",
                "find-generic-password",
                "-s",
                CODEX_KEYCHAIN_SERVICE,
                "-a",
                acct,
                "-w",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        parsed = json.loads(proc.stdout.strip())
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        return None


def mcp_remote_paths(
    url: str = IDRIVE_MCP_URL,
    auth_dir: Path = DEFAULT_MCP_AUTH_DIR,
) -> tuple[Path, Path, str]:
    """Return (client_info_path, tokens_path, url_hash) for mcp-remote."""
    url_hash = mcp_remote_url_hash(url)
    return (
        auth_dir / f"{url_hash}_client_info.json",
        auth_dir / f"{url_hash}_tokens.json",
        url_hash,
    )


def _expires_at_ms(entry: dict[str, Any] | None) -> int:
    """Extract expires_at in epoch milliseconds from a token record."""
    if not entry:
        return 0
    raw = entry.get("expires_at")
    if isinstance(raw, (int, float)):
        val = int(raw)
        # Normalize seconds -> milliseconds if an older record used seconds.
        return val * 1000 if 0 < val < 10_000_000_000 else val
    return 0


def sync_from_keychain(
    url: str = IDRIVE_MCP_URL,
    auth_dir: Path = DEFAULT_MCP_AUTH_DIR,
    keychain_reader: Callable[[], dict[str, Any] | None] = read_codex_keychain_credential,
) -> dict[str, Any]:
    """Sync fresher IDrive OAuth credentials from Keychain into mcp-remote cache.

    Never overwrites a newer mcp-remote token cache (e.g., one already refreshed
    by mcp-remote). Returns a non-secret status summary dict.
    """
    client_path, tokens_path, url_hash = mcp_remote_paths(url, auth_dir)
    existing_tokens = read_json_safe(tokens_path)
    existing_client = read_json_safe(client_path)

    cred = keychain_reader()
    if not cred or not isinstance(cred.get("token_response"), dict):
        return {
            "synced": False,
            "reason": "no_keychain_credential",
            "has_local_tokens": bool(existing_tokens and existing_tokens.get("access_token")),
        }

    tr = cred["token_response"]
    kc_access = tr.get("access_token")
    kc_exp_ms = _expires_at_ms(cred)
    local_exp_ms = _expires_at_ms(existing_tokens)

    if not kc_access:
        return {
            "synced": False,
            "reason": "keychain_missing_access_token",
            "has_local_tokens": bool(existing_tokens and existing_tokens.get("access_token")),
        }

    # Preserve local cache if it is strictly newer or equal and already has client_info.
    if existing_tokens and existing_client and local_exp_ms >= kc_exp_ms:
        return {
            "synced": False,
            "reason": "local_cache_up_to_date",
            "has_local_tokens": True,
            "local_expires_at_ms": local_exp_ms,
        }

    port = mcp_remote_default_port(url_hash)
    scope = tr.get("scope") or " ".join(IDRIVE_SCOPES)
    issuer = cred.get("issuer") or IDRIVE_AUTH_SERVER_URL

    if cred.get("client_id"):
        client_info = {
            "redirect_uris": [f"http://localhost:{port}/oauth/callback"],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "application_type": "native",
            "client_name": "MCP CLI Proxy",
            "scope": scope,
            "client_id": cred["client_id"],
            "issuer": issuer,
        }
        atomic_write_json(client_path, client_info, mode=0o600)

    tokens_payload: dict[str, Any] = {
        "access_token": kc_access,
        "token_type": "Bearer",
        "expires_in": tr.get("expires_in", 1800),
        "scope": scope,
        "issuer": issuer,
    }
    if tr.get("refresh_token"):
        tokens_payload["refresh_token"] = tr["refresh_token"]
    if kc_exp_ms:
        tokens_payload["expires_at"] = kc_exp_ms

    atomic_write_json(tokens_path, tokens_payload, mode=0o600)
    return {
        "synced": True,
        "reason": "synced_from_keychain",
        "has_local_tokens": True,
        "expires_at_ms": kc_exp_ms,
    }


def summarize_auth_state(
    url: str = IDRIVE_MCP_URL,
    auth_dir: Path = DEFAULT_MCP_AUTH_DIR,
    include_keychain: bool = True,
) -> dict[str, Any]:
    """Return redacted OAuth token & registration metadata without secret bytes."""
    client_path, tokens_path, url_hash = mcp_remote_paths(url, auth_dir)
    client_info = read_json_safe(client_path)
    tokens = read_json_safe(tokens_path)
    now_ms = int(time.time() * 1000)

    local_exp_ms = _expires_at_ms(tokens)
    summary: dict[str, Any] = {
        "url": url,
        "url_hash": url_hash,
        "default_callback_port": mcp_remote_default_port(url_hash),
        "mcp_remote_cache": {
            "client_info_exists": client_path.is_file(),
            "tokens_exists": tokens_path.is_file(),
            "has_access_token": bool(tokens and tokens.get("access_token")),
            "has_refresh_token": bool(tokens and tokens.get("refresh_token")),
            "has_client_id": bool(client_info and client_info.get("client_id")),
            "scope": (tokens or {}).get("scope") or (client_info or {}).get("scope"),
            "expires_at_ms": local_exp_ms or None,
            "ttl_seconds": round((local_exp_ms - now_ms) / 1000.0, 1) if local_exp_ms else None,
        },
    }
    if include_keychain:
        cred = read_codex_keychain_credential()
        tr = (cred or {}).get("token_response") or {}
        kc_exp_ms = _expires_at_ms(cred)
        summary["codex_keychain"] = {
            "available": bool(cred),
            "has_access_token": bool(tr.get("access_token")),
            "has_refresh_token": bool(tr.get("refresh_token")),
            "has_client_id": bool(cred and cred.get("client_id")),
            "scope": tr.get("scope"),
            "expires_at_ms": kc_exp_ms or None,
            "ttl_seconds": round((kc_exp_ms - now_ms) / 1000.0, 1) if kc_exp_ms else None,
        }
    return summary
