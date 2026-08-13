"""Command-line interface for explicit local Longtask Studio actions."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .engine import Engine, EngineError
from .model import SpecError, TaskSpec
from .storage import LedgerLimitError, PathSafetyError, Workspace, WorkspaceBusyError
from .web import serve


def _task_from_path(path: Path) -> TaskSpec:
    return TaskSpec.from_dict(json.loads(path.read_text(encoding="utf-8")))


def _engine_from_workspace(path: Path) -> Engine:
    workspace = Workspace(path)
    raw = workspace.load_task()
    if raw is None:
        raise EngineError("workspace has no started task")
    return Engine(TaskSpec.from_dict(raw), workspace)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="longtask-studio",
        description="Budgeted, approval-gated, simulation-only long task workbench",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate a task packet without starting it")
    validate.add_argument("task", type=Path)

    start = sub.add_parser("start", help="create workspace-local task state")
    start.add_argument("task", type=Path)
    start.add_argument("--workspace", type=Path, required=True)

    for name in ("run", "resume", "status", "report"):
        command = sub.add_parser(name)
        command.add_argument("--workspace", type=Path, required=True)

    approve = sub.add_parser("approve", help="grant one explicit local step approval")
    approve.add_argument("step_id")
    approve.add_argument("--workspace", type=Path, required=True)
    approve.add_argument("--actor", required=True)
    approve.add_argument("--note", default="")

    server = sub.add_parser("serve", help="serve the read-only dashboard on loopback")
    server.add_argument("--workspace", type=Path, required=True)
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    return parser


def run_cli(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "validate":
            task = _task_from_path(args.task)
            print(json.dumps({"valid": True, "task_id": task.id, "steps": len(task.steps)}, sort_keys=True))
            return 0
        if args.command == "start":
            task = _task_from_path(args.task)
            state = Engine(task, Workspace(args.workspace)).start()
            print(json.dumps(state, ensure_ascii=False, sort_keys=True))
            return 0
        engine = _engine_from_workspace(args.workspace)
        if args.command in {"run", "resume"}:
            state = engine.run()
            print(json.dumps(state, ensure_ascii=False, sort_keys=True))
            return 0 if state["status"] == "completed" else 2
        if args.command == "approve":
            state = engine.approve(args.step_id, args.actor, args.note)
            print(json.dumps(state, ensure_ascii=False, sort_keys=True))
            return 0
        if args.command == "status":
            state = engine.workspace.load_state()
            print(json.dumps(state, ensure_ascii=False, sort_keys=True))
            return 0
        if args.command == "report":
            path = engine.report()
            print(json.dumps({"report": str(path), "status": engine.workspace.load_state()["status"]}, sort_keys=True))
            return 0
        if args.command == "serve":
            serve(args.workspace, args.host, args.port)
            return 0
    except (
        OSError,
        json.JSONDecodeError,
        SpecError,
        EngineError,
        PathSafetyError,
        WorkspaceBusyError,
        LedgerLimitError,
        ValueError,
    ) as exc:
        print(json.dumps({"error": str(exc), "type": type(exc).__name__}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 1


def main() -> None:
    raise SystemExit(run_cli())
