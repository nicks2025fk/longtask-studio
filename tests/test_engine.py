import tempfile
import unittest
from pathlib import Path

from longtask_studio.engine import Engine, EngineError
from longtask_studio.model import TaskSpec
from longtask_studio.storage import Workspace
from test_model_and_storage import valid_task


def engine_for(data: dict, root: Path) -> Engine:
    return Engine(TaskSpec.from_dict(data), Workspace(root))


class EngineTests(unittest.TestCase):
    def test_stops_for_approval_then_resumes_after_receipt(self) -> None:
        data = valid_task()
        data["steps"][0]["requires_approval"] = True
        with tempfile.TemporaryDirectory() as tmp:
            engine = engine_for(data, Path(tmp))
            state = engine.run()
            self.assertEqual(state["status"], "awaiting_approval")
            self.assertFalse((Path(tmp) / "artifacts/brief.md").exists())
            engine.approve("draft", actor="local-reviewer", note="Synthetic scope reviewed")
            state = engine.run()
            self.assertEqual(state["status"], "completed")

    def test_budget_stops_before_oversized_step(self) -> None:
        data = valid_task()
        data["budgets"]["max_units"] = 1
        with tempfile.TemporaryDirectory() as tmp:
            state = engine_for(data, Path(tmp)).run()
            self.assertEqual(state["status"], "budget_exhausted")
            self.assertFalse((Path(tmp) / "artifacts/brief.md").exists())

    def test_fail_once_recovers_without_repeating_completed_steps(self) -> None:
        data = valid_task()
        data["steps"] = [
            data["steps"][0],
            {
                "id": "recover",
                "title": "Prove recovery",
                "kind": "fail_once",
                "units": 1,
                "requires_approval": False,
                "params": {"path": "artifacts/recovered.txt", "content": "Recovered"},
            },
        ]
        data["acceptance"].append(
            {"id": "recovered", "type": "contains", "path": "artifacts/recovered.txt", "value": "Recovered"}
        )
        with tempfile.TemporaryDirectory() as tmp:
            engine = engine_for(data, Path(tmp))
            failed = engine.run()
            self.assertEqual(failed["status"], "failed")
            first_hash = failed["steps"]["draft"]["artifact_sha256"]
            completed = engine.run()
            self.assertEqual(completed["status"], "completed")
            self.assertEqual(completed["steps"]["draft"]["attempts"], 1)
            self.assertEqual(completed["steps"]["draft"]["artifact_sha256"], first_hash)

    def test_acceptance_failure_is_not_completion(self) -> None:
        data = valid_task()
        data["acceptance"][0] = {
            "id": "missing-phrase",
            "type": "contains",
            "path": "artifacts/brief.md",
            "value": "not present",
        }
        with tempfile.TemporaryDirectory() as tmp:
            state = engine_for(data, Path(tmp)).run()
            self.assertEqual(state["status"], "acceptance_failed")
            self.assertFalse(state["acceptance"][0]["passed"])

    def test_approval_is_only_valid_for_gated_step(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            engine = engine_for(valid_task(), Path(tmp))
            engine.start()
            with self.assertRaisesRegex(EngineError, "does not require approval"):
                engine.approve("draft", actor="reviewer")


if __name__ == "__main__":
    unittest.main()
