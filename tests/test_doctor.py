"""Tests for idrive_mcp.doctor."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from idrive_mcp.doctor import run_doctor


class DoctorTests(unittest.TestCase):
    def test_run_doctor_offline_mocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with patch(
                "idrive_mcp.doctor.check_http_discovery",
                return_value={"mcp_endpoint": {"status": 401}},
            ), patch(
                "idrive_mcp.auth.read_codex_keychain_credential",
                return_value=None,
            ):
                report = run_doctor(home=home, auth_dir=home / "auth", live=False)
                self.assertEqual(report["discovery"]["mcp_endpoint"]["status"], 401)
                self.assertIn("auth", report)
                self.assertIn("runtimes", report)


if __name__ == "__main__":
    unittest.main()
