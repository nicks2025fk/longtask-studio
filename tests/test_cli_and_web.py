import json
import tempfile
import unittest
from pathlib import Path

from longtask_studio.cli import run_cli
from longtask_studio.web import SecurityError, build_handler, validate_bind_host
from test_model_and_storage import valid_task


class CliTests(unittest.TestCase):
    def test_validate_and_status_commands_return_machine_readable_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task_path = root / "task.json"
            task_path.write_text(json.dumps(valid_task()), encoding="utf-8")
            self.assertEqual(run_cli(["validate", str(task_path)]), 0)
            self.assertEqual(run_cli(["start", str(task_path), "--workspace", str(root)]), 0)
            self.assertEqual(run_cli(["status", "--workspace", str(root)]), 0)


class WebSecurityTests(unittest.TestCase):
    def test_server_only_accepts_loopback_hosts(self) -> None:
        self.assertEqual(validate_bind_host("127.0.0.1"), "127.0.0.1")
        self.assertEqual(validate_bind_host("localhost"), "localhost")
        with self.assertRaises(SecurityError):
            validate_bind_host("0.0.0.0")

    def test_handler_exposes_get_only_api_with_security_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = build_handler(Path(tmp))
            self.assertTrue(hasattr(handler, "do_GET"))
            self.assertFalse(hasattr(handler, "do_POST"))
            headers = handler.security_headers
            self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_dashboard_declares_an_inline_favicon_to_avoid_unhandled_requests(self) -> None:
        html = (
            Path(__file__).parents[1]
            / "src"
            / "longtask_studio"
            / "web_assets"
            / "index.html"
        ).read_text(encoding="utf-8")
        self.assertIn('rel="icon" href="data:,"', html)


if __name__ == "__main__":
    unittest.main()
