"""Idempotent multi-runtime MCP provisioner for IDrive MCP."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .auth import atomic_write_json
from .constants import EXTRA_BIN_DIRS, IDRIVE_MCP_URL, IDRIVE_SCOPES


@dataclass(frozen=True)
class RuntimeTarget:
    """Declarative specification for one AI client runtime MCP config."""

    id: str
    path_rel: str
    kind: str  # json_mcp_servers | json_opencode | json_unified | toml_codex | yaml_hermes
    description: str
    use_stdio_bridge: bool = False
    trust: bool = False
    enabled_key: str | None = None


DEFAULT_RUNTIME_TARGETS: tuple[RuntimeTarget, ...] = (
    RuntimeTarget(
        id="antigravity",
        path_rel=".gemini/config/mcp_config.json",
        kind="json_mcp_servers",
        description="Antigravity global MCP config",
        use_stdio_bridge=True,
    ),
    RuntimeTarget(
        id="gemini-cli",
        path_rel=".gemini/settings.json",
        kind="json_mcp_servers",
        description="Antigravity CLI / Gemini CLI settings",
        use_stdio_bridge=True,
        trust=True,
    ),
    RuntimeTarget(
        id="kilo",
        path_rel=".config/kilo/kilo.jsonc",
        kind="json_kilo",
        description="Kilo Code MCP config",
        use_stdio_bridge=True,
        enabled_key="enabled",
    ),
    RuntimeTarget(
        id="cursor",
        path_rel=".cursor/mcp.json",
        kind="json_mcp_servers",
        description="Cursor MCP config",
        use_stdio_bridge=False,
    ),
    RuntimeTarget(
        id="claude",
        path_rel=".claude.json",
        kind="json_mcp_servers",
        description="Claude Code global config",
        use_stdio_bridge=False,
    ),
    RuntimeTarget(
        id="opencode",
        path_rel=".config/opencode/opencode.json",
        kind="json_opencode",
        description="OpenCode MCP config",
        use_stdio_bridge=False,
    ),
    RuntimeTarget(
        id="codex",
        path_rel=".codex/config.toml",
        kind="toml_codex",
        description="Codex CLI config",
        use_stdio_bridge=False,
    ),
    RuntimeTarget(
        id="hermes",
        path_rel=".hermes/config.yaml",
        kind="yaml_hermes",
        description="Hermes Agent config",
        use_stdio_bridge=True,
    ),
)


def _strip_jsonc_comments(text: str) -> str:
    """Strip // and /* */ comments outside JSON string literals."""
    pattern = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', re.DOTALL)
    return pattern.sub(lambda m: m.group(1) if m.group(1) else "", text)


def _resolve_bridge_command(bridge_bin: str | None) -> tuple[str, list[str]]:
    if bridge_bin:
        return bridge_bin, ["serve"]
    local_bin = Path.home() / ".local" / "bin" / "idrive-mcp"
    if local_bin.exists():
        return str(local_bin), ["serve"]
    return "/Users/kcbflux/.local/node/bin/mcp-remote", [IDRIVE_MCP_URL]


def _build_mcp_servers_entry(
    target: RuntimeTarget, bridge_bin: str | None = None
) -> dict[str, Any]:
    cmd, args = _resolve_bridge_command(bridge_bin)
    if target.id == "kilo":
        return {
            "type": "local",
            "enabled": True,
            "command": [cmd, *args],
        }
    if target.use_stdio_bridge:
        entry: dict[str, Any] = {"command": cmd, "args": args}
        if target.id == "antigravity":
            entry["env"] = {"PATH": ":".join([*EXTRA_BIN_DIRS, "/usr/bin", "/bin", "/usr/sbin", "/sbin"])}
        if target.trust:
            entry["trust"] = True
        return entry
    return {"type": "http", "url": IDRIVE_MCP_URL}


def _provision_json_mcp_servers(
    path: Path, target: RuntimeTarget, dry_run: bool, bridge_bin: str | None
) -> str:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(_strip_jsonc_comments(raw))
    servers = data.setdefault("mcpServers", {})
    desired = _build_mcp_servers_entry(target, bridge_bin=bridge_bin)
    if servers.get("idrive") == desired:
        return "unchanged"
    action = "updated" if "idrive" in servers else "added"
    servers["idrive"] = desired
    if not dry_run:
        atomic_write_json(path, data, mode=0o600 if path.stat().st_mode & 0o077 == 0 else 0o644)
    return action


def _provision_opencode(
    path: Path, _target: RuntimeTarget, dry_run: bool, _bridge_bin: str | None
) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    mcp = data.setdefault("mcp", {})
    servers = mcp.setdefault("servers", {})
    desired = {"type": "remote", "url": IDRIVE_MCP_URL, "disabled": False}
    if servers.get("idrive") == desired:
        return "unchanged"
    action = "updated" if "idrive" in servers else "added"
    servers["idrive"] = desired
    if not dry_run:
        atomic_write_json(path, data)
    return action


def _provision_kilo(
    path: Path, target: RuntimeTarget, dry_run: bool, bridge_bin: str | None
) -> str:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(_strip_jsonc_comments(raw))
    servers = data.setdefault("mcp", {})
    desired = _build_mcp_servers_entry(target, bridge_bin=bridge_bin)
    if servers.get("idrive") == desired:
        return "unchanged"
    action = "updated" if "idrive" in servers else "added"
    servers["idrive"] = desired
    if not dry_run:
        atomic_write_json(path, data)
    return action


def _provision_codex_toml(
    path: Path, _target: RuntimeTarget, dry_run: bool, _bridge_bin: str | None
) -> str:
    text = path.read_text(encoding="utf-8")
    if "[mcp_servers.idrive]" in text:
        return "unchanged"
    block = f'\n[mcp_servers.idrive]\nurl = "{IDRIVE_MCP_URL}"\n'
    if not dry_run:
        path.write_text(text.rstrip() + "\n" + block, encoding="utf-8")
    return "added"


def _provision_hermes_yaml(
    path: Path, _target: RuntimeTarget, dry_run: bool, bridge_bin: str | None
) -> str:
    text = path.read_text(encoding="utf-8")
    cmd, args = _resolve_bridge_command(bridge_bin)
    if re.search(r"^\s{2}idrive:\s*$", text, flags=re.MULTILINE):
        # Update only if pointing at raw mcp-remote and bridge_bin is explicitly requested.
        if bridge_bin and "mcp-remote" in text:
            pattern = re.compile(
                r"(^\s{2}idrive:\n\s{4}command: )[^\n]+(\n\s{4}args:\n\s{6}- )[^\n]+",
                flags=re.MULTILINE,
            )
            new_text, count = pattern.subn(rf"\g<1>{cmd}\g<2>{args[0]}", text, count=1)
            if count and new_text != text:
                if not dry_run:
                    path.write_text(new_text, encoding="utf-8")
                return "updated"
        return "unchanged"

    match = re.search(r"^mcp_servers:\s*$", text, flags=re.MULTILINE)
    if not match:
        return "skipped_no_mcp_servers_key"
    insert_block = (
        f"  idrive:\n"
        f"    command: {cmd}\n"
        f"    args:\n"
        f"      - {args[0]}\n"
        f"    lazy: true\n"
        f"    idle_timeout_seconds: 300\n"
    )
    pos = match.end() + 1
    new_text = text[:pos] + insert_block + text[pos:]
    if not dry_run:
        path.write_text(new_text, encoding="utf-8")
    return "added"


def provision_workspace_unified(
    unified_path: Path, dry_run: bool = False
) -> dict[str, Any]:
    """Ensure idrive is registered in Workspace connectors/configs/mcp-unified.json."""
    if not unified_path.is_file():
        return {"id": "workspace-unified", "path": str(unified_path), "status": "missing"}
    data = json.loads(unified_path.read_text(encoding="utf-8"))
    connectors = data.setdefault("connectors", [])
    desired = {
        "id": "idrive",
        "name": "IDrive Cloud Backup & Drive MCP",
        "type": "remote",
        "transport": "http",
        "url": IDRIVE_MCP_URL,
        "env_keys": [],
        "required_scopes": list(IDRIVE_SCOPES),
        "enabled": True,
        "health_status": "healthy",
        "notes": "Official IDrive MCP server (Streamable HTTP + OAuth PKCE); authenticated via mcp-remote (~/.mcp-auth/mcp-remote-v1/) and Codex Keychain",
    }
    for idx, conn in enumerate(connectors):
        if conn.get("id") == "idrive":
            if conn == desired:
                return {"id": "workspace-unified", "path": str(unified_path), "status": "unchanged"}
            connectors[idx] = desired
            if not dry_run:
                atomic_write_json(unified_path, data)
            return {"id": "workspace-unified", "path": str(unified_path), "status": "updated"}
    connectors.append(desired)
    if not dry_run:
        atomic_write_json(unified_path, data)
    return {"id": "workspace-unified", "path": str(unified_path), "status": "added"}


_HANDLERS: dict[str, Callable[[Path, RuntimeTarget, bool, str | None], str]] = {
    "json_mcp_servers": _provision_json_mcp_servers,
    "json_kilo": _provision_kilo,
    "json_opencode": _provision_opencode,
    "toml_codex": _provision_codex_toml,
    "yaml_hermes": _provision_hermes_yaml,
}


def provision_all(
    home: Path | None = None,
    workspace_root: Path | None = None,
    dry_run: bool = False,
    bridge_bin: str | None = None,
) -> list[dict[str, Any]]:
    """Provision IDrive MCP across all present runtime configuration files."""
    base_home = home or Path.home()
    results: list[dict[str, Any]] = []

    for target in DEFAULT_RUNTIME_TARGETS:
        path = base_home / target.path_rel
        if not path.is_file():
            results.append({"id": target.id, "path": str(path), "status": "not_installed"})
            continue
        handler = _HANDLERS[target.kind]
        status = handler(path, target, dry_run, bridge_bin)
        results.append({"id": target.id, "path": str(path), "status": status})

    if workspace_root:
        unified = workspace_root / "connectors" / "configs" / "mcp-unified.json"
        results.append(provision_workspace_unified(unified, dry_run=dry_run))

    return results


def audit_runtimes(
    home: Path | None = None,
    workspace_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Read-only check of whether idrive is configured in each runtime target."""
    base_home = home or Path.home()
    report: list[dict[str, Any]] = []

    for target in DEFAULT_RUNTIME_TARGETS:
        path = base_home / target.path_rel
        if not path.is_file():
            report.append({"id": target.id, "path": str(path), "present": False, "configured": False})
            continue
        configured = False
        try:
            raw = path.read_text(encoding="utf-8")
            if target.kind == "json_mcp_servers":
                configured = "idrive" in json.loads(_strip_jsonc_comments(raw)).get("mcpServers", {})
            elif target.kind == "json_kilo":
                configured = "idrive" in json.loads(_strip_jsonc_comments(raw)).get("mcp", {})
            elif target.kind == "json_opencode":
                configured = "idrive" in json.loads(raw).get("mcp", {}).get("servers", {})
            elif target.kind == "toml_codex":
                configured = "[mcp_servers.idrive]" in raw
            elif target.kind == "yaml_hermes":
                configured = bool(re.search(r"^\s{2}idrive:\s*$", raw, flags=re.MULTILINE))
        except (OSError, ValueError):
            configured = False
        report.append({"id": target.id, "path": str(path), "present": True, "configured": configured})

    if workspace_root:
        unified = workspace_root / "connectors" / "configs" / "mcp-unified.json"
        configured = False
        if unified.is_file():
            try:
                data = json.loads(unified.read_text(encoding="utf-8"))
                configured = any(c.get("id") == "idrive" for c in data.get("connectors", []))
            except (OSError, ValueError):
                configured = False
        report.append(
            {"id": "workspace-unified", "path": str(unified), "present": unified.is_file(), "configured": configured}
        )
    return report
