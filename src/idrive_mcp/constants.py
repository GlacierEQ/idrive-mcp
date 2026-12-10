"""Shared constants and deterministic identifiers for IDrive MCP."""

from __future__ import annotations

import hashlib
from pathlib import Path

__version__ = "0.1.0"

IDRIVE_MCP_URL = "https://mcp.idrive.com/mcp"
IDRIVE_PROTECTED_RESOURCE_URL = (
    "https://mcp.idrive.com/.well-known/oauth-protected-resource/mcp"
)
IDRIVE_AUTH_SERVER_URL = "https://www.idrive.com"
IDRIVE_AUTH_METADATA_URL = (
    "https://www.idrive.com/.well-known/oauth-authorization-server"
)

IDRIVE_SCOPES = (
    "drive.read",
    "drive.write",
    "backup.read",
    "backup.write",
    "share.read",
    "share.write",
)

CODEX_KEYCHAIN_SERVICE = "Codex MCP Credentials"
CODEX_IDRIVE_ACCOUNT_PREFIX = "idrive|"
CODEX_KEYCHAIN_ACCOUNT_FALLBACK = "idrive|3f5574d740bf21e3"

DEFAULT_MCP_AUTH_DIR = Path.home() / ".mcp-auth" / "mcp-remote-v1"

EXTRA_BIN_DIRS = (
    "/Users/kcbflux/.local/node/bin",
    "/Users/kcbflux/.local/bin",
    "/opt/homebrew/bin",
    "/usr/local/bin",
)


def mcp_remote_url_hash(url: str = IDRIVE_MCP_URL) -> str:
    """Compute the md5 hash mcp-remote uses for ~/.mcp-auth/mcp-remote-v1 filenames."""
    return hashlib.md5(url.encode("utf-8")).hexdigest()


def mcp_remote_default_port(url_hash: str) -> int:
    """Reproduce mcp-remote's deterministic OAuth callback port from a URL hash."""
    offset = int(url_hash[:4], 16)
    return 3335 + (offset % 45816)
