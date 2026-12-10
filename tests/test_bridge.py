"""Tests for idrive_mcp.bridge."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from idrive_mcp.bridge import augmented_env, probe_stdio_server, resolve_mcp_remote_cmd


class BridgeTests(unittest.TestCase):
    def test_augmented_env_prepends_extra_bins_without_duplicates(self) -> None:
        env = augmented_env({"PATH": "/usr/bin:/Users/kcbflux/.local/bin"})
        parts = env["PATH"].split(":")
        self.assertEqual(parts[0], "/Users/kcbflux/.local/node/bin")
        self.assertEqual(parts.count("/Users/kcbflux/.local/bin"), 1)

    def test_resolve_mcp_remote_cmd_finds_executable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "mcp-remote"
            fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_bin.chmod(0o755)
            cmd = resolve_mcp_remote_cmd({"PATH": tmp})
            self.assertEqual(cmd, [str(fake_bin)])

    def test_probe_stdio_server_with_mock_mcp_process(self) -> None:
        mock_server = """
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    m = msg.get("method")
    if m == "initialize":
        print(json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":{"serverInfo":{"name":"mock-idrive","version":"1.0"}}}), flush=True)
    elif m == "tools/list":
        print(json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":{"tools":[{"name":"cloud_backup_list_devices"}]}}), flush=True)
    elif m == "tools/call":
        print(json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":{"isError":False,"content":[{"type":"text","text":"[]"}]}}), flush=True)
"""
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "mock_mcp.py"
            script.write_text(mock_server, encoding="utf-8")
            res = probe_stdio_server(
                command=[sys.executable, str(script)],
                auth_dir=Path(tmp) / "auth",
                call_device_list=True,
                timeout_s=5.0,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["server_info"]["name"], "mock-idrive")
            self.assertEqual(res["tools"], ["cloud_backup_list_devices"])
            self.assertTrue(res["devices_check"]["ok"])


if __name__ == "__main__":
    unittest.main()
