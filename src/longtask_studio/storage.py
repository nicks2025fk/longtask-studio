"""Contained workspace storage and tamper-evident event receipts."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class PathSafetyError(ValueError):
    """Raised when an artifact path escapes or targets protected state."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Workspace:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.internal_dir = self.root / ".longtask"
        self.state_path = self.internal_dir / "state.json"
        self.task_path = self.internal_dir / "task.json"
        self.ledger_path = self.internal_dir / "ledger.jsonl"

    def ensure_internal(self) -> None:
        self.internal_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    def artifact_path(self, relative: str) -> Path:
        if not isinstance(relative, str) or not relative.strip():
            raise PathSafetyError("artifact path must be a non-empty relative string")
        candidate = Path(relative)
        if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
            raise PathSafetyError("artifact path must be normalized and relative")
        if candidate.parts[0] in {".git", ".longtask"}:
            raise PathSafetyError("artifact path targets a protected directory")
        resolved = (self.root / candidate).resolve(strict=False)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise PathSafetyError("artifact path escapes the workspace") from exc
        return resolved

    def write_artifact(self, relative: str, content: str, append: bool = False) -> Dict[str, Any]:
        target = self.artifact_path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        if append:
            with target.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
        else:
            self._atomic_text(target, content)
        payload = target.read_bytes()
        return {
            "path": target.relative_to(self.root).as_posix(),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }

    def _atomic_text(self, target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".%s." % target.name, dir=str(target.parent), text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def save_state(self, state: Dict[str, Any]) -> None:
        self.ensure_internal()
        self._atomic_text(self.state_path, json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    def load_state(self) -> Optional[Dict[str, Any]]:
        if not self.state_path.exists():
            return None
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def save_task(self, task: Dict[str, Any]) -> None:
        self.ensure_internal()
        if self.task_path.exists():
            existing = json.loads(self.task_path.read_text(encoding="utf-8"))
            if canonical_json(existing) != canonical_json(task):
                raise ValueError("workspace already contains a different task")
            return
        self._atomic_text(self.task_path, json.dumps(task, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    def load_task(self) -> Optional[Dict[str, Any]]:
        if not self.task_path.exists():
            return None
        return json.loads(self.task_path.read_text(encoding="utf-8"))

    def append_event(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        self.ensure_internal()
        previous = self.read_events(limit=1, newest_first=True)
        event = {
            "event_id": str(uuid.uuid4()),
            "timestamp": utc_now(),
            "type": event_type,
            "data": data,
            "previous_receipt_hash": previous[0]["receipt_hash"] if previous else None,
        }
        event["receipt_hash"] = hashlib.sha256(canonical_json(event).encode("utf-8")).hexdigest()
        with self.ledger_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(canonical_json(event) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return event

    def read_events(self, limit: Optional[int] = None, newest_first: bool = False) -> List[Dict[str, Any]]:
        if not self.ledger_path.exists():
            return []
        events = [json.loads(line) for line in self.ledger_path.read_text(encoding="utf-8").splitlines() if line]
        if newest_first:
            events.reverse()
        return events[:limit] if limit is not None else events
