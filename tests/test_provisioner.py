"""Tests for idrive_mcp.provisioner."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from idrive_mcp.provisioner import audit_runtimes, provision_all


class ProvisionerTests(unittest.TestCase):
    def test_provision_all_idempotent_across_all_runtimes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            ws = Path(tmp) / "ws"
            (home / ".gemini" / "config").mkdir(parents=True)
            (home / ".config" / "kilo").mkdir(parents=True)
            (home / ".cursor").mkdir(parents=True)
            (home / ".config" / "opencode").mkdir(parents=True)
            (home / ".codex").mkdir(parents=True)
            (home / ".hermes").mkdir(parents=True)
            (ws / "connectors" / "configs").mkdir(parents=True)

            (home / ".gemini" / "config" / "mcp_config.json").write_text('{"mcpServers":{}}')
            (home / ".gemini" / "settings.json").write_text('{"mcpServers":{}}')
            (home / ".config" / "kilo" / "kilo.jsonc").write_text('{\n  // comment\n  "mcpServers": {}\n}\n')
            (home / ".cursor" / "mcp.json").write_text('{"mcpServers":{}}')
            (home / ".claude.json").write_text('{"mcpServers":{}}')
            (home / ".config" / "opencode" / "opencode.json").write_text('{"mcp":{"servers":{}}}')
            (home / ".codex" / "config.toml").write_text('model = "gpt-5"\n')
            (home / ".hermes" / "config.yaml").write_text("mcp_servers:\n  browse:\n    command: browse\n")
            (ws / "connectors" / "configs" / "mcp-unified.json").write_text('{"connectors":[]}')

            # Dry run leaves files unchanged
            dry = provision_all(home=home, workspace_root=ws, dry_run=True, bridge_bin="/usr/local/bin/idrive-mcp")
            self.assertTrue(all(r["status"] == "added" for r in dry))
            audit_before = audit_runtimes(home=home, workspace_root=ws)
            self.assertTrue(all(not r["configured"] for r in audit_before))

            # Real run adds everywhere
            res1 = provision_all(home=home, workspace_root=ws, dry_run=False, bridge_bin="/usr/local/bin/idrive-mcp")
            self.assertTrue(all(r["status"] == "added" for r in res1))

            # Re-run is completely idempotent
            res2 = provision_all(home=home, workspace_root=ws, dry_run=False, bridge_bin="/usr/local/bin/idrive-mcp")
            self.assertTrue(all(r["status"] == "unchanged" for r in res2))

            audit_after = audit_runtimes(home=home, workspace_root=ws)
            self.assertTrue(all(r["configured"] for r in audit_after))

            kilo_data = json.loads((home / ".config" / "kilo" / "kilo.jsonc").read_text())
            self.assertEqual(
                kilo_data["mcpServers"]["idrive"]["command"],
                ["/usr/local/bin/idrive-mcp", "serve"],
            )


if __name__ == "__main__":
    unittest.main()
