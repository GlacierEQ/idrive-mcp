"""Resilient stdio MCP bridge and live JSON-RPC probe for IDrive MCP."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from .auth import sync_from_keychain
from .constants import DEFAULT_MCP_AUTH_DIR, EXTRA_BIN_DIRS, IDRIVE_MCP_URL


def augmented_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return a copy of the environment with Node/local bin paths prepended."""
    env = dict(base_env if base_env is not None else os.environ)
    current = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    merged: list[str] = []
    for entry in [*EXTRA_BIN_DIRS, *current]:
        if entry not in merged:
            merged.append(entry)
    env["PATH"] = os.pathsep.join(merged)
    return env


def resolve_mcp_remote_cmd(env: dict[str, str] | None = None) -> list[str]:
    """Locate the mcp-remote binary or fall back to npx -y mcp-remote."""
    search_path = (env or augmented_env()).get("PATH", "")
    direct = shutil.which("mcp-remote", path=search_path)
    if direct:
        return [direct]
    npx = shutil.which("npx", path=search_path)
    if npx:
        return [npx, "-y", "mcp-remote"]
    raise FileNotFoundError(
        "Neither 'mcp-remote' nor 'npx' was found on PATH. Install Node.js and mcp-remote."
    )


def serve_stdio(
    url: str = IDRIVE_MCP_URL,
    auth_dir: Path = DEFAULT_MCP_AUTH_DIR,
    extra_args: list[str] | None = None,
) -> int:
    """Sync fresher Keychain credentials if present, then exec mcp-remote."""
    sync_from_keychain(url=url, auth_dir=auth_dir)
    env = augmented_env()
    cmd = [*resolve_mcp_remote_cmd(env), url, *(extra_args or [])]
    os.execvpe(cmd[0], cmd, env)
    return 0  # unreachable after execvpe


def _drain_stream(stream: Any, target: list[str]) -> None:
    """Read lines from a subprocess stream until EOF."""
    if stream is None:
        return
    for line in stream:
        target.append(line.rstrip("\n"))


def _wait_for_lines(
    proc: subprocess.Popen[str],
    out_lines: list[str],
    count: int,
    timeout_s: float,
) -> bool:
    """Poll until out_lines reaches count or the subprocess exits/times out."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if len(out_lines) >= count:
            return True
        if proc.poll() is not None:
            return False
        time.sleep(0.15)
    return len(out_lines) >= count


def _send_rpc(proc: subprocess.Popen[str], payload: dict[str, Any]) -> None:
    """Write and flush a single JSON-RPC line to the child stdin."""
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()


def _shutdown_proc(
    proc: subprocess.Popen[str],
    t_out: threading.Thread,
    t_err: threading.Thread,
) -> None:
    """Terminate subprocess cleanly and close all stdio pipes."""
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)
    t_out.join(timeout=1)
    t_err.join(timeout=1)
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        if pipe is not None:
            try:
                pipe.close()
            except OSError:
                pass


def _run_probe_sequence(
    proc: subprocess.Popen[str],
    out_lines: list[str],
    call_device_list: bool,
    timeout_s: float,
    result: dict[str, Any],
) -> None:
    """Execute initialize, tools/list, and optional device-list RPC calls."""
    _send_rpc(
        proc,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "idrive-mcp-doctor", "version": "0.1.0"},
            },
        },
    )
    if not _wait_for_lines(proc, out_lines, 1, timeout_s):
        result["error"] = "Timed out or exited waiting for initialize response"
        return

    init_msg = json.loads(out_lines[0])
    result["server_info"] = (init_msg.get("result") or {}).get("serverInfo")

    _send_rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
    _send_rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    if not _wait_for_lines(proc, out_lines, 2, timeout_s):
        result["error"] = "Timed out waiting for tools/list response"
        return

    tools_msg = json.loads(out_lines[1])
    tools = (tools_msg.get("result") or {}).get("tools") or []
    result["tools"] = [t.get("name") for t in tools if isinstance(t, dict)]

    if call_device_list:
        _send_rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "cloud_backup_list_devices", "arguments": {}},
            },
        )
        if _wait_for_lines(proc, out_lines, 3, timeout_s):
            call_res = json.loads(out_lines[2]).get("result") or {}
            is_err = bool(call_res.get("isError"))
            result["devices_check"] = {"ok": not is_err, "is_error": is_err}
        else:
            result["devices_check"] = {"ok": False, "error": "timeout"}

    result["ok"] = bool(result["server_info"]) and len(result["tools"]) > 0


def probe_stdio_server(
    command: list[str] | None = None,
    url: str = IDRIVE_MCP_URL,
    auth_dir: Path = DEFAULT_MCP_AUTH_DIR,
    call_device_list: bool = False,
    timeout_s: float = 20.0,
) -> dict[str, Any]:
    """Run a live initialize + tools/list (+ optional read-only call) over stdio."""
    sync_from_keychain(url=url, auth_dir=auth_dir)
    env = augmented_env()
    cmd = command or [*resolve_mcp_remote_cmd(env), url]

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        env=env,
    )
    out_lines: list[str] = []
    err_lines: list[str] = []
    t_out = threading.Thread(target=_drain_stream, args=(proc.stdout, out_lines), daemon=True)
    t_err = threading.Thread(target=_drain_stream, args=(proc.stderr, err_lines), daemon=True)
    t_out.start()
    t_err.start()

    result: dict[str, Any] = {
        "command": cmd,
        "ok": False,
        "server_info": None,
        "tools": [],
        "devices_check": None,
        "stderr_tail": [],
    }
    try:
        _run_probe_sequence(proc, out_lines, call_device_list, timeout_s, result)
        return result
    finally:
        _shutdown_proc(proc, t_out, t_err)
        result["stderr_tail"] = err_lines[-10:]
