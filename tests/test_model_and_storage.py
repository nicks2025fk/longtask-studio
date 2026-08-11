import json
import tempfile
import unittest
from pathlib import Path

from longtask_studio.model import SpecError, TaskSpec
from longtask_studio.storage import PathSafetyError, Workspace


def valid_task() -> dict:
    return {
        "schema_version": 1,
        "id": "synthetic-brief",
        "title": "Synthetic research brief",
        "target_user": "Research lead",
        "outcome": "A cited synthetic brief",
        "budgets": {"max_steps": 4, "max_units": 10, "max_seconds": 60},
        "steps": [
            {
                "id": "draft",
                "title": "Draft brief",
                "kind": "write_artifact",
                "units": 2,
                "requires_approval": False,
                "params": {"path": "artifacts/brief.md", "content": "Synthetic only"},
            }
        ],
        "acceptance": [
            {"id": "brief-exists", "type": "artifact_exists", "path": "artifacts/brief.md"}
        ],
    }


class TaskSpecTests(unittest.TestCase):
    def test_parses_a_valid_task(self) -> None:
        task = TaskSpec.from_dict(valid_task())
        self.assertEqual(task.id, "synthetic-brief")
        self.assertEqual(task.steps[0].kind, "write_artifact")

    def test_rejects_unknown_executor(self) -> None:
        data = valid_task()
        data["steps"][0]["kind"] = "shell"
        with self.assertRaisesRegex(SpecError, "unsupported step kind"):
            TaskSpec.from_dict(data)

    def test_rejects_unknown_fields(self) -> None:
        data = valid_task()
        data["steps"][0]["command"] = "echo unsafe"
        with self.assertRaisesRegex(SpecError, "unknown fields"):
            TaskSpec.from_dict(data)


class WorkspaceTests(unittest.TestCase):
    def test_rejects_traversal_and_internal_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(Path(tmp))
            for candidate in ("../escape.txt", "/tmp/escape.txt", ".git/config", ".longtask/state.json"):
                with self.subTest(candidate=candidate), self.assertRaises(PathSafetyError):
                    workspace.artifact_path(candidate)

    def test_rejects_symlink_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            (root / "linked").symlink_to(Path(outside), target_is_directory=True)
            workspace = Workspace(root)
            with self.assertRaises(PathSafetyError):
                workspace.artifact_path("linked/escape.txt")

    def test_state_is_atomic_and_ledger_has_receipt_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(Path(tmp))
            workspace.save_state({"status": "pending"})
            self.assertEqual(workspace.load_state()["status"], "pending")
            event = workspace.append_event("run_started", {"task_id": "synthetic-brief"})
            self.assertEqual(len(event["receipt_hash"]), 64)
            stored = json.loads(workspace.ledger_path.read_text().splitlines()[0])
            self.assertEqual(stored["receipt_hash"], event["receipt_hash"])


if __name__ == "__main__":
    unittest.main()
