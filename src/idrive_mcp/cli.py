"""CLI entrypoint for idrive-mcp."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .auth import sync_from_keychain
from .bridge import probe_stdio_server, serve_stdio
from .constants import IDRIVE_MCP_URL, __version__
from .doctor import run_doctor
from .provisioner import provision_all


def _default_workspace_root() -> Path | None:
    candidate = Path("/Users/kcbflux/Workspace")
    return candidate if (candidate / "connectors" / "configs" / "mcp-unified.json").is_file() else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="idrive-mcp",
        description="Resilient OAuth bridge, provisioner, and diagnostics for IDrive MCP.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Sync OAuth cache and launch mcp-remote stdio bridge")
    p_serve.add_argument("--url", default=IDRIVE_MCP_URL)
    p_serve.add_argument("extra_args", nargs=argparse.REMAINDER)

    p_sync = sub.add_parser("sync-auth", help="Sync Keychain OAuth tokens into ~/.mcp-auth/mcp-remote-v1")
    p_sync.add_argument("--url", default=IDRIVE_MCP_URL)

    p_prov = sub.add_parser("provision", help="Idempotently register idrive across AI agent runtimes")
    p_prov.add_argument("--dry-run", action="store_true")
    p_prov.add_argument("--bridge-bin", default=None, help="Path to idrive-mcp executable")
    p_prov.add_argument("--workspace", default=None, help="Workspace root containing connectors/configs/mcp-unified.json")

    p_doc = sub.add_parser("doctor", help="Inspect discovery endpoints, token TTL, runtimes, and live MCP")
    p_doc.add_argument("--live", action="store_true", help="Run live initialize + tools/list via stdio bridge")
    p_doc.add_argument("--live-call", action="store_true", help="Also invoke read-only cloud_backup_list_devices")
    p_doc.add_argument("--workspace", default=None)

    p_tools = sub.add_parser("tools", help="List available IDrive MCP tools via live stdio probe")
    p_tools.add_argument("--url", default=IDRIVE_MCP_URL)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        return serve_stdio(url=args.url, extra_args=args.extra_args)

    if args.command == "sync-auth":
        res = sync_from_keychain(url=args.url)
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "provision":
        ws = Path(args.workspace) if args.workspace else _default_workspace_root()
        res = provision_all(workspace_root=ws, dry_run=args.dry_run, bridge_bin=args.bridge_bin)
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "doctor":
        ws = Path(args.workspace) if args.workspace else _default_workspace_root()
        res = run_doctor(workspace_root=ws, live=args.live or args.live_call, live_call=args.live_call)
        print(json.dumps(res, indent=2))
        if args.live and not (res.get("live_stdio") or {}).get("ok"):
            return 1
        return 0

    if args.command == "tools":
        res = probe_stdio_server(url=args.url)
        print(json.dumps({"server_info": res.get("server_info"), "tools": res.get("tools")}, indent=2))
        return 0 if res.get("ok") else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
