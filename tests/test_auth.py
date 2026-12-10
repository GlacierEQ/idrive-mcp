"""Tests for idrive_mcp.auth and constants."""

from __future__ import annotations

import json
import stat
import tempfile
import unittest
from pathlib import Path

from idrive_mcp.auth import summarize_auth_state, sync_from_keychain
from idrive_mcp.constants import (
    IDRIVE_MCP_URL,
    mcp_remote_default_port,
    mcp_remote_url_hash,
)


class AuthTests(unittest.TestCase):
    def test_hash_and_port_deterministic(self) -> None:
        h = mcp_remote_url_hash(IDRIVE_MCP_URL)
        self.assertEqual(h, "3733286b13f7ad63b68e4d07b860a9b8")
        self.assertEqual(mcp_remote_default_port(h), 17466)

    def test_sync_from_keychain_writes_0600_and_respects_newer_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            auth_dir = Path(tmp) / "mcp-remote-v1"
            fake_cred = {
                "client_id": "test-client-id",
                "issuer": "https://www.idrive.com",
                "expires_at": 2_000_000_000_000,
                "token_response": {
                    "access_token": "tok-access-1",
                    "refresh_token": "tok-refresh-1",
                    "expires_in": 1800,
                    "scope": "drive.read backup.read",
                },
            }

            res = sync_from_keychain(
                url=IDRIVE_MCP_URL,
                auth_dir=auth_dir,
                keychain_reader=lambda: fake_cred,
            )
            self.assertTrue(res["synced"])

            h = mcp_remote_url_hash(IDRIVE_MCP_URL)
            c_path = auth_dir / f"{h}_client_info.json"
            t_path = auth_dir / f"{h}_tokens.json"
            self.assertTrue(c_path.is_file())
            self.assertTrue(t_path.is_file())
            self.assertEqual(stat.S_IMODE(c_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(t_path.stat().st_mode), 0o600)

            # Simulate mcp-remote refreshing to a newer timestamp -> Keychain should not overwrite
            tokens = json.loads(t_path.read_text(encoding="utf-8"))
            tokens["access_token"] = "tok-refreshed-2"
            tokens["expires_at"] = 2_000_005_000_000
            t_path.write_text(json.dumps(tokens), encoding="utf-8")

            res2 = sync_from_keychain(
                url=IDRIVE_MCP_URL,
                auth_dir=auth_dir,
                keychain_reader=lambda: fake_cred,
            )
            self.assertFalse(res2["synced"])
            self.assertEqual(res2["reason"], "local_cache_up_to_date")
            self.assertEqual(
                json.loads(t_path.read_text(encoding="utf-8"))["access_token"],
                "tok-refreshed-2",
            )

    def test_summarize_auth_state_redacts_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            auth_dir = Path(tmp)
            h = mcp_remote_url_hash(IDRIVE_MCP_URL)
            (auth_dir / f"{h}_tokens.json").write_text(
                json.dumps(
                    {
                        "access_token": "SUPER_SECRET_TOKEN_XYZ",
                        "refresh_token": "SUPER_SECRET_REFRESH_XYZ",
                        "scope": "drive.read",
                        "expires_at": 2_000_000_000_000,
                    }
                ),
                encoding="utf-8",
            )
            summary = summarize_auth_state(auth_dir=auth_dir, include_keychain=False)
            dumped = json.dumps(summary)
            self.assertNotIn("SUPER_SECRET_TOKEN_XYZ", dumped)
            self.assertNotIn("SUPER_SECRET_REFRESH_XYZ", dumped)
            self.assertTrue(summary["mcp_remote_cache"]["has_access_token"])
            self.assertTrue(summary["mcp_remote_cache"]["has_refresh_token"])


if __name__ == "__main__":
    unittest.main()
