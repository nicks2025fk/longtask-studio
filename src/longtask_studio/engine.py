"""Budgeted, approval-gated, simulation-only task engine."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from .model import AcceptanceSpec, StepSpec, TaskSpec
from .storage import PathSafetyError, Workspace, utc_now


class EngineError(RuntimeError):
    """Raised for invalid run transitions."""


class SimulatedStepFailure(RuntimeError):
    """Expected one-time failure used to prove recovery."""


class Engine:
    def __init__(self, task: TaskSpec, workspace: Workspace):
        self.task = task
        self.workspace = workspace

    def start(self) -> Dict[str, Any]:
        with self.workspace.exclusive_lock():
            return self._start_locked()

    def _start_locked(self) -> Dict[str, Any]:
        existing = self.workspace.load_state()
        if existing is not None:
            self.workspace.save_task(self.task.to_dict())
            return existing
        now = utc_now()
        state = {
            "run_id": "run-%s" % hashlib.sha256((self.task.id + now).encode("utf-8")).hexdigest()[:12],
            "task_id": self.task.id,
            "status": "pending",
            "current_step": 0,
            "started_at": now,
            "updated_at": now,
            "budget": {
                "max_steps": self.task.budgets.max_steps,
                "max_units": self.task.budgets.max_units,
                "max_seconds": self.task.budgets.max_seconds,
                "steps_used": 0,
                "units_used": 0,
            },
            "steps": {
                step.id: {"status": "queued", "attempts": 0, "units": step.units}
                for step in self.task.steps
            },
            "approvals": {},
            "acceptance": [],
            "error": None,
        }
        self.workspace.save_task(self.task.to_dict())
        self.workspace.append_event("run_started", {"run_id": state["run_id"], "task_id": self.task.id})
        self.workspace.save_state(state)
        return state

    def approve(self, step_id: str, actor: str, note: str = "") -> Dict[str, Any]:
        with self.workspace.exclusive_lock():
            actor = actor.strip()
            if not actor:
                raise EngineError("approval actor is required")
            step = next((item for item in self.task.steps if item.id == step_id), None)
            if step is None:
                raise EngineError("unknown step: %s" % step_id)
            if not step.requires_approval:
                raise EngineError("step %s does not require approval" % step_id)
            state = self._start_locked()
            step_state = state["steps"][step_id]
            if step_state["status"] == "completed":
                raise EngineError("completed step cannot be approved")
            if step_id in state["approvals"]:
                raise EngineError("step %s is already approved" % step_id)
            receipt = {
                "step_id": step_id,
                "actor": actor,
                "note": note.strip()[:1000],
                "approved_at": utc_now(),
            }
            event = self.workspace.append_event("approval_granted", receipt)
            receipt["receipt_hash"] = event["receipt_hash"]
            state["approvals"][step_id] = receipt
            step_state["status"] = "queued"
            state["status"] = "pending"
            self._save(state)
            return state

    def run(self) -> Dict[str, Any]:
        with self.workspace.exclusive_lock():
            return self._run_locked()

    def _run_locked(self) -> Dict[str, Any]:
        state = self._start_locked()
        if state["status"] == "completed":
            return state
        state["status"] = "running"
        state["error"] = None
        self._save(state)
        while state["current_step"] < len(self.task.steps):
            index = state["current_step"]
            step = self.task.steps[index]
            step_state = state["steps"][step.id]
            if step_state["status"] == "completed":
                state["current_step"] += 1
                continue
            if self._budget_would_exhaust(state, step):
                state["status"] = "budget_exhausted"
                state["error"] = "budget would be exceeded before step %s" % step.id
                self.workspace.append_event(
                    "budget_exhausted",
                    {"step_id": step.id, "budget": dict(state["budget"])},
                )
                self._save(state)
                return state
            if step.requires_approval and step.id not in state["approvals"]:
                step_state["status"] = "approval_required"
                state["status"] = "awaiting_approval"
                self.workspace.append_event("approval_required", {"step_id": step.id, "title": step.title})
                self._save(state)
                return state
            step_state["attempts"] += 1
            step_state["status"] = "running"
            self.workspace.append_event(
                "step_started",
                {"step_id": step.id, "attempt": step_state["attempts"], "units": step.units},
            )
            self._save(state)
            try:
                artifact = self._execute(step, step_state["attempts"])
            except Exception as exc:
                step_state["status"] = "failed"
                step_state["error"] = str(exc)[:2000]
                state["status"] = "failed"
                state["error"] = "step %s failed: %s" % (step.id, exc)
                self.workspace.append_event(
                    "step_failed",
                    {"step_id": step.id, "attempt": step_state["attempts"], "error": str(exc)[:2000]},
                )
                self._save(state)
                return state
            state["budget"]["steps_used"] += 1
            state["budget"]["units_used"] += step.units
            if self._deadline_exhausted(state):
                step_state.update(
                    {
                        "status": "budget_exhausted",
                        "artifact": artifact["path"],
                        "artifact_bytes": artifact["bytes"],
                        "artifact_sha256": artifact["sha256"],
                        "error": "wall-clock budget expired before step completion could be committed",
                    }
                )
                return self._stop_for_deadline(state, step.id, "after_step")
            step_state.update(
                {
                    "status": "completed",
                    "completed_at": utc_now(),
                    "artifact": artifact["path"],
                    "artifact_bytes": artifact["bytes"],
                    "artifact_sha256": artifact["sha256"],
                    "error": None,
                }
            )
            state["current_step"] += 1
            self.workspace.append_event(
                "step_completed",
                {"step_id": step.id, "artifact": artifact, "units_used": state["budget"]["units_used"]},
            )
            self._save(state)
        state["acceptance"] = []
        for check in self.task.acceptance:
            if self._deadline_exhausted(state):
                return self._stop_for_deadline(state, None, "before_acceptance")
            state["acceptance"].append(self._check(check))
            if self._deadline_exhausted(state):
                return self._stop_for_deadline(state, None, "after_acceptance")
        if all(item["passed"] for item in state["acceptance"]):
            state["status"] = "completed"
            state["error"] = None
            self.workspace.append_event("run_completed", {"checks": state["acceptance"]})
            self._save(state)
            self.report()
        else:
            state["status"] = "acceptance_failed"
            state["error"] = "one or more acceptance checks failed"
            self.workspace.append_event("acceptance_failed", {"checks": state["acceptance"]})
            self._save(state)
        return state

    def _budget_would_exhaust(self, state: Dict[str, Any], step: StepSpec) -> bool:
        budget = state["budget"]
        return (
            budget["steps_used"] + 1 > budget["max_steps"]
            or budget["units_used"] + step.units > budget["max_units"]
            or self._deadline_exhausted(state)
        )

    def _deadline_exhausted(self, state: Dict[str, Any]) -> bool:
        elapsed = (
            datetime.now(timezone.utc) - datetime.fromisoformat(state["started_at"])
        ).total_seconds()
        return elapsed >= state["budget"]["max_seconds"]

    def _stop_for_deadline(
        self, state: Dict[str, Any], step_id: Optional[str], phase: str
    ) -> Dict[str, Any]:
        state["status"] = "budget_exhausted"
        state["error"] = "wall-clock budget expired during %s" % phase.replace("_", " ")
        self.workspace.append_event(
            "budget_exhausted",
            {"step_id": step_id, "phase": phase, "budget": dict(state["budget"])},
        )
        self._save(state)
        return state

    def _execute(self, step: StepSpec, attempt: int) -> Dict[str, Any]:
        params = step.params
        if step.kind == "fail_once" and attempt == 1:
            raise SimulatedStepFailure("synthetic first-attempt failure")
        if step.kind in {"write_artifact", "fail_once"}:
            content = params["content"]
            return self.workspace.write_artifact(params["path"], content)
        if step.kind == "append_artifact":
            return self.workspace.write_artifact(params["path"], params["content"], append=True)
        if step.kind == "simulate_research":
            lines = [
                "# Synthetic Research Brief",
                "",
                "## Question",
                params["question"],
                "",
                "## Synthetic sources",
            ]
            lines.extend("- %s" % source for source in params["sources"])
            lines.extend(["", "## Findings"])
            lines.extend("- %s" % finding for finding in params["findings"])
            lines.extend(["", "> This artifact uses synthetic data and performs no network access.", ""])
            return self.workspace.write_artifact(params["path"], "\n".join(lines))
        if step.kind == "simulate_coding":
            lines = [
                "# Synthetic Coding Result",
                "",
                "Language: `%s`" % params["language"],
                "",
                params["summary"],
                "",
                "## Simulated checks",
            ]
            lines.extend("- %s" % item for item in params["tests"])
            lines.append("")
            return self.workspace.write_artifact(params["path"], "\n".join(lines))
        raise EngineError("unsupported executor reached runtime")

    def _check(self, check: AcceptanceSpec) -> Dict[str, Any]:
        passed = False
        detail = "artifact does not exist"
        try:
            payload = self.workspace.read_artifact(check.path)
        except (FileNotFoundError, OSError, PathSafetyError):
            payload = None
        if payload is not None and check.type == "artifact_exists":
            passed = True
            detail = "artifact exists"
        elif payload is not None and check.type == "contains":
            try:
                passed = str(check.value) in payload.decode("utf-8")
                detail = "required text present" if passed else "required text missing"
            except UnicodeDecodeError:
                detail = "artifact is not UTF-8 text"
        elif payload is not None and check.type == "min_bytes":
            size = len(payload)
            passed = size >= int(check.value)
            detail = "%d bytes; minimum %d" % (size, check.value)
        return {"id": check.id, "type": check.type, "path": check.path, "passed": passed, "detail": detail}

    def report(self, output: Optional[Path] = None) -> Path:
        with self.workspace.exclusive_lock():
            state = self._start_locked()
            output = output or (self.workspace.root / "LONGTASK_REPORT.md")
            if output.resolve().parent != self.workspace.root:
                raise EngineError("report output must be in workspace root")
            lines = [
                "# Longtask Studio Run Report",
                "",
                "- Task: %s" % self.task.title,
                "- Run: `%s`" % state["run_id"],
                "- Status: **%s**" % state["status"],
                "- Outcome: %s" % self.task.outcome,
                "- Budget: %d/%d steps, %d/%d units"
                % (
                    state["budget"]["steps_used"],
                    state["budget"]["max_steps"],
                    state["budget"]["units_used"],
                    state["budget"]["max_units"],
                ),
                "",
                "## Plan receipts",
                "",
            ]
            for step in self.task.steps:
                item = state["steps"][step.id]
                digest = item.get("artifact_sha256", "-")
                lines.append("- `%s` %s: %s; receipt `%s`" % (step.id, step.title, item["status"], digest))
            lines.extend(["", "## Acceptance", ""])
            for item in state.get("acceptance", []):
                lines.append("- [%s] `%s`: %s" % ("x" if item["passed"] else " ", item["id"], item["detail"]))
            lines.extend(["", "No shell or network access was available to task executors.", ""])
            self.workspace.write_artifact(output.name, "\n".join(lines))
            return output

    def _save(self, state: Dict[str, Any]) -> None:
        state["updated_at"] = utc_now()
        self.workspace.save_state(state)
