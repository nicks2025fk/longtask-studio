import contextlib
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from longtask_studio.engine import Engine
from longtask_studio.model import TaskSpec
from longtask_studio.storage import Workspace
from longtask_studio.web import build_handler
from test_model_and_storage import valid_task


class DashboardBoundaryTests(unittest.TestCase):
    def test_rejects_non_loopback_host_header_and_preserves_local_access(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from http.server import ThreadingHTTPServer

            server = ThreadingHTTPServer(("127.0.0.1", 0), build_handler(Path(tmp)))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                connection.request("GET", "/api/state", headers={"Host": "attacker.example"})
                rejected = connection.getresponse()
                rejected.read()
                self.assertEqual(rejected.status, 421)

                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                connection.request(
                    "GET",
                    "/api/state",
                    headers={"Host": "127.0.0.1:%d" % server.server_port},
                )
                allowed = connection.getresponse()
                allowed.read()
                self.assertEqual(allowed.status, 200)
                self.assertEqual(allowed.getheader("Cross-Origin-Resource-Policy"), "same-origin")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_ledger_api_reads_only_the_bounded_recent_tail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from http.server import ThreadingHTTPServer

            workspace = Workspace(Path(tmp))
            workspace.ensure_internal()
            recent = [
                {"type": "event-%d" % index, "receipt_hash": ("%064d" % index)}
                for index in range(100)
            ]
            workspace.ledger_path.write_text(
                "not-json\n" + "\n".join(json.dumps(event) for event in recent) + "\n",
                encoding="utf-8",
            )
            server = ThreadingHTTPServer(("127.0.0.1", 0), build_handler(Path(tmp)))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                connection.request(
                    "GET",
                    "/api/ledger",
                    headers={"Host": "127.0.0.1:%d" % server.server_port},
                )
                response = connection.getresponse()
                payload = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(payload["events"], list(reversed(recent)))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


class WorkspaceConcurrencyTests(unittest.TestCase):
    def test_second_writer_fails_closed_while_workspace_is_locked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = Workspace(root)
            second = Workspace(root)
            engine = Engine(TaskSpec.from_dict(valid_task()), second)
            self.assertTrue(hasattr(first, "exclusive_lock"), "workspace lock is missing")
            with first.exclusive_lock():
                with self.assertRaisesRegex(RuntimeError, "already in use"):
                    engine.run()

    def test_busy_lock_attempts_do_not_leak_file_descriptors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first = Workspace(Path(tmp))
            second = Workspace(Path(tmp))
            before = len(list(Path("/dev/fd").iterdir()))
            with first.exclusive_lock():
                for _ in range(20):
                    with self.assertRaisesRegex(RuntimeError, "already in use"):
                        with second.exclusive_lock():
                            pass
            after = len(list(Path("/dev/fd").iterdir()))
            self.assertLessEqual(after, before + 1)

    def test_same_workspace_object_does_not_treat_another_thread_as_reentrant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(Path(tmp))
            entered = []
            finished = threading.Event()

            def contend() -> None:
                try:
                    with workspace.exclusive_lock():
                        entered.append(True)
                except RuntimeError:
                    pass
                finally:
                    finished.set()

            with workspace.exclusive_lock():
                thread = threading.Thread(target=contend)
                thread.start()
                self.assertTrue(finished.wait(timeout=2))
            thread.join(timeout=2)
            self.assertEqual(entered, [])

    def test_cli_reports_a_busy_workspace_without_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task_path = root / "task.json"
            task_path.write_text(json.dumps(valid_task()), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                start_code = run_cli(["start", str(task_path), "--workspace", str(root)])
            self.assertEqual(start_code, 0)
            output = io.StringIO()
            with Workspace(root).exclusive_lock(), contextlib.redirect_stderr(output):
                code = run_cli(["run", "--workspace", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("already in use", output.getvalue())


class LedgerBoundaryTests(unittest.TestCase):
    def test_newest_limited_read_does_not_parse_unrequested_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(Path(tmp))
            workspace.ensure_internal()
            newest = {"type": "latest", "receipt_hash": "a" * 64}
            workspace.ledger_path.write_text(
                "not-json\n" + json.dumps(newest) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(workspace.read_events(limit=1, newest_first=True), [newest])

    def test_append_rejects_an_oversized_ledger_before_parsing_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(Path(tmp))
            workspace.ensure_internal()
            with workspace.ledger_path.open("wb") as handle:
                handle.truncate(10_000_001)
            with self.assertRaisesRegex(RuntimeError, "ledger.*limit"):
                workspace.append_event("blocked", {})

    def test_duplicate_approval_does_not_grow_the_ledger(self) -> None:
        data = valid_task()
        data["steps"][0]["requires_approval"] = True
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(TaskSpec.from_dict(data), Workspace(Path(tmp)))
            engine.approve("draft", actor="reviewer")
            before = len(engine.workspace.read_events())
            with self.assertRaisesRegex(RuntimeError, "already approved"):
                engine.approve("draft", actor="reviewer")
            self.assertEqual(len(engine.workspace.read_events()), before)

    def test_short_os_write_cannot_leave_a_partial_ledger_event(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(Path(tmp))
            real_write = os.write
            shortened = []

            def short_once(descriptor, payload):
                if not shortened and len(payload) > 2:
                    shortened.append(True)
                    half = len(payload) // 2
                    return real_write(descriptor, payload[:half])
                return real_write(descriptor, payload)

            with mock.patch("longtask_studio.storage.os.write", side_effect=short_once):
                written = workspace.append_event("durable", {"bounded": True})
            self.assertEqual(workspace.read_events()[-1]["receipt_hash"], written["receipt_hash"])

    def test_ledger_read_refuses_a_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            workspace = Workspace(Path(tmp))
            workspace.ensure_internal()
            external = Path(outside) / "ledger.jsonl"
            external.write_text('{"receipt_hash": "external"}\n', encoding="utf-8")
            workspace.ledger_path.symlink_to(external)
            with self.assertRaisesRegex(ValueError, "unsafe ledger"):
                workspace.read_events()


class FilesystemBoundaryTests(unittest.TestCase):
    def test_internal_files_and_appended_artifacts_ignore_permissive_umask(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.umask(0)
            try:
                workspace = Workspace(Path(tmp))
                workspace.save_task(valid_task())
                workspace.save_state({"status": "pending"})
                workspace.append_event("created", {})
                workspace.write_artifact("artifacts/note.txt", "first\n", append=True)
            finally:
                os.umask(previous)
            self.assertEqual(workspace.internal_dir.stat().st_mode & 0o777, 0o700)
            for path in (
                workspace.task_path,
                workspace.state_path,
                workspace.ledger_path,
                Path(tmp) / "artifacts/note.txt",
            ):
                with self.subTest(path=path.name):
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_atomic_write_cannot_be_redirected_by_parent_symlink_swap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            safe_parent = root / "artifacts"
            safe_parent.mkdir()
            workspace = Workspace(root)
            original_check = workspace.artifact_path

            def check_then_swap(relative):
                checked = original_check(relative)
                safe_parent.rmdir()
                safe_parent.symlink_to(Path(outside), target_is_directory=True)
                return checked

            with mock.patch.object(workspace, "artifact_path", side_effect=check_then_swap):
                try:
                    workspace.write_artifact("artifacts/receipt.txt", "contained")
                except (OSError, ValueError):
                    pass
            self.assertFalse((Path(outside) / "receipt.txt").exists())

    def test_internal_state_read_refuses_a_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            workspace = Workspace(Path(tmp))
            workspace.ensure_internal()
            external = Path(outside) / "state.json"
            external.write_text('{"status": "external"}', encoding="utf-8")
            workspace.state_path.symlink_to(external)
            with self.assertRaisesRegex(ValueError, "unsafe internal file"):
                workspace.load_state()

    def test_append_refuses_a_non_regular_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            artifacts.mkdir()
            os.mkfifo(str(artifacts / "pipe"))
            workspace = Workspace(root)
            with self.assertRaisesRegex(ValueError, "regular file"):
                workspace.write_artifact("artifacts/pipe", "blocked", append=True)


class DeadlineBoundaryTests(unittest.TestCase):
    def test_step_that_finishes_after_deadline_is_not_marked_completed(self) -> None:
        data = valid_task()
        data["budgets"]["max_seconds"] = 1
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(TaskSpec.from_dict(data), Workspace(Path(tmp)))
            state = engine.start()
            started = datetime.fromisoformat(state["started_at"])
            with mock.patch("longtask_studio.engine.datetime") as clock:
                clock.fromisoformat.side_effect = datetime.fromisoformat
                clock.now.side_effect = [
                    started + timedelta(milliseconds=500),
                    started + timedelta(seconds=2),
                ]
                final = engine.run()
            self.assertEqual(final["status"], "budget_exhausted")
            self.assertNotEqual(final["steps"]["draft"]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
from longtask_studio.cli import run_cli
