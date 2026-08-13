"""Contained workspace storage and tamper-evident event receipts."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

try:  # POSIX is the supported security boundary for the MVP.
    import fcntl
except ImportError:  # pragma: no cover - exercised only on unsupported platforms
    fcntl = None


MAX_LEDGER_BYTES = 10_000_000
MAX_LEDGER_EVENTS = 10_000
MAX_LEDGER_EVENT_BYTES = 262_144
MAX_ARTIFACT_BYTES = 100_000_000


class PathSafetyError(ValueError):
    """Raised when an artifact path escapes or targets protected state."""


class WorkspaceBusyError(RuntimeError):
    """Raised when another process owns the workspace transition lock."""


class LedgerLimitError(RuntimeError):
    """Raised before the bounded evidence ledger would exceed a hard limit."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _write_all(descriptor: int, payload: bytes) -> None:
    remaining = memoryview(payload)
    while remaining:
        written = os.write(descriptor, remaining)
        if written <= 0:
            raise OSError("filesystem write made no progress")
        remaining = remaining[written:]


class Workspace:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.internal_dir = self.root / ".longtask"
        self.state_path = self.internal_dir / "state.json"
        self.task_path = self.internal_dir / "task.json"
        self.ledger_path = self.internal_dir / "ledger.jsonl"
        self.ledger_meta_path = self.internal_dir / "ledger-meta.json"
        self.lock_path = self.internal_dir / "workspace.lock"
        self._lock_depth = 0
        self._lock_handle: Optional[int] = None
        self._lock_owner: Optional[int] = None

    def ensure_internal(self) -> None:
        try:
            self.internal_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
        except FileExistsError:
            info = self.internal_dir.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise PathSafetyError("internal workspace path must be a real directory")
        os.chmod(str(self.internal_dir), 0o700, follow_symlinks=False)

    @contextmanager
    def exclusive_lock(self) -> Iterator[None]:
        """Hold one non-blocking, process-wide workspace transition lock."""
        thread_id = threading.get_ident()
        if self._lock_depth and self._lock_owner == thread_id:
            self._lock_depth += 1
            try:
                yield
            finally:
                self._lock_depth -= 1
            return
        if fcntl is None:
            raise WorkspaceBusyError("workspace locking is unavailable on this platform")
        self.ensure_internal()
        flags = os.O_RDWR | os.O_CREAT
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(str(self.lock_path), flags, 0o600)
        os.fchmod(descriptor, 0o600)
        acquired = False
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WorkspaceBusyError("workspace is already in use by another writer") from exc
            acquired = True
            self._lock_handle = descriptor
            self._lock_owner = thread_id
            self._lock_depth = 1
            yield
        finally:
            if acquired:
                self._lock_depth = 0
                self._lock_handle = None
                self._lock_owner = None
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
                finally:
                    os.close(descriptor)
            else:
                os.close(descriptor)

    def _parts(self, relative: str) -> Tuple[str, ...]:
        if not isinstance(relative, str) or not relative.strip():
            raise PathSafetyError("artifact path must be a non-empty relative string")
        candidate = Path(relative)
        if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
            raise PathSafetyError("artifact path must be normalized and relative")
        if any(part in {".git", ".longtask"} for part in candidate.parts):
            raise PathSafetyError("artifact path targets a protected directory")
        return tuple(candidate.parts)

    def artifact_path(self, relative: str) -> Path:
        parts = self._parts(relative)
        resolved = (self.root.joinpath(*parts)).resolve(strict=False)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise PathSafetyError("artifact path escapes the workspace") from exc
        return resolved

    @contextmanager
    def _open_parent(self, relative: str, create: bool = True) -> Iterator[Tuple[int, str]]:
        parts = self._parts(relative)
        directory_flags = os.O_RDONLY
        if hasattr(os, "O_DIRECTORY"):
            directory_flags |= os.O_DIRECTORY
        if hasattr(os, "O_NOFOLLOW"):
            directory_flags |= os.O_NOFOLLOW
        descriptor = os.open(str(self.root), directory_flags)
        try:
            for part in parts[:-1]:
                if create:
                    try:
                        os.mkdir(part, 0o700, dir_fd=descriptor)
                    except FileExistsError:
                        pass
                child = os.open(part, directory_flags, dir_fd=descriptor)
                info = os.fstat(child)
                if not stat.S_ISDIR(info.st_mode):
                    os.close(child)
                    raise PathSafetyError("artifact parent must be a real directory")
                os.fchmod(child, 0o700)
                os.close(descriptor)
                descriptor = child
            yield descriptor, parts[-1]
        except OSError as exc:
            raise PathSafetyError("artifact path contains an unsafe filesystem component") from exc
        finally:
            os.close(descriptor)

    def _atomic_bytes(self, relative: str, payload: bytes) -> None:
        if len(payload) > MAX_ARTIFACT_BYTES:
            raise PathSafetyError("artifact exceeds the maximum size")
        with self._open_parent(relative) as (parent_fd, name):
            temporary = ".%s.%s.tmp" % (name, uuid.uuid4().hex)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            descriptor: Optional[int] = None
            try:
                descriptor = os.open(temporary, flags, 0o600, dir_fd=parent_fd)
                os.fchmod(descriptor, 0o600)
                with os.fdopen(descriptor, "wb", closefd=True) as handle:
                    descriptor = None
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
                os.fsync(parent_fd)
            finally:
                if descriptor is not None:
                    os.close(descriptor)
                try:
                    os.unlink(temporary, dir_fd=parent_fd)
                except FileNotFoundError:
                    pass

    def _append_bytes(self, relative: str, payload: bytes) -> bytes:
        with self._open_parent(relative) as (parent_fd, name):
            flags = os.O_RDWR | os.O_APPEND | os.O_CREAT
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            descriptor = os.open(name, flags, 0o600, dir_fd=parent_fd)
            try:
                os.fchmod(descriptor, 0o600)
                info = os.fstat(descriptor)
                if not stat.S_ISREG(info.st_mode):
                    raise PathSafetyError("artifact must be a regular file")
                current = info.st_size
                if current + len(payload) > MAX_ARTIFACT_BYTES:
                    raise PathSafetyError("artifact exceeds the maximum size")
                _write_all(descriptor, payload)
                os.fsync(descriptor)
                os.lseek(descriptor, 0, os.SEEK_SET)
                chunks = []
                remaining = current + len(payload)
                while remaining:
                    chunk = os.read(descriptor, min(65_536, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                return b"".join(chunks)
            finally:
                os.close(descriptor)

    def write_artifact(self, relative: str, content: str, append: bool = False) -> Dict[str, Any]:
        payload = content.encode("utf-8")
        with self.exclusive_lock():
            if append:
                complete = self._append_bytes(relative, payload)
            else:
                self._atomic_bytes(relative, payload)
                complete = payload
        return {
            "path": Path(*self._parts(relative)).as_posix(),
            "bytes": len(complete),
            "sha256": hashlib.sha256(complete).hexdigest(),
        }

    def read_artifact(self, relative: str) -> bytes:
        with self._open_parent(relative, create=False) as (parent_fd, name):
            flags = os.O_RDONLY
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            descriptor = os.open(name, flags, dir_fd=parent_fd)
            try:
                info = os.fstat(descriptor)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ARTIFACT_BYTES:
                    raise PathSafetyError("artifact must be a bounded regular file")
                chunks = []
                remaining = info.st_size
                while remaining:
                    chunk = os.read(descriptor, min(65_536, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                return b"".join(chunks)
            finally:
                os.close(descriptor)

    def _atomic_internal_text(self, name: str, text: str) -> None:
        self.ensure_internal()
        temporary = self.internal_dir / (".%s.%s.tmp" % (name, uuid.uuid4().hex))
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(str(temporary), flags, 0o600)
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n", closefd=True) as handle:
                descriptor = -1
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(str(temporary), str(self.internal_dir / name))
            os.chmod(str(self.internal_dir / name), 0o600, follow_symlinks=False)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass

    def _read_internal_text(self, name: str, maximum: int = MAX_LEDGER_BYTES) -> str:
        path = self.internal_dir / name
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(str(path), flags)
        except FileNotFoundError:
            raise
        except OSError as exc:
            raise PathSafetyError("unsafe internal file: %s" % name) from exc
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
                raise PathSafetyError("unsafe internal file: %s" % name)
            chunks = []
            remaining = info.st_size
            while remaining:
                chunk = os.read(descriptor, min(65_536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            return b"".join(chunks).decode("utf-8")
        finally:
            os.close(descriptor)

    def save_state(self, state: Dict[str, Any]) -> None:
        with self.exclusive_lock():
            self._atomic_internal_text(
                "state.json",
                json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            )

    def load_state(self) -> Optional[Dict[str, Any]]:
        try:
            text = self._read_internal_text("state.json")
        except FileNotFoundError:
            return None
        return json.loads(text)

    def save_task(self, task: Dict[str, Any]) -> None:
        with self.exclusive_lock():
            self.ensure_internal()
            try:
                existing_text = self._read_internal_text("task.json")
            except FileNotFoundError:
                existing_text = None
            if existing_text is not None:
                existing = json.loads(existing_text)
                if canonical_json(existing) != canonical_json(task):
                    raise ValueError("workspace already contains a different task")
                return
            self._atomic_internal_text(
                "task.json",
                json.dumps(task, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            )

    def load_task(self) -> Optional[Dict[str, Any]]:
        try:
            text = self._read_internal_text("task.json")
        except FileNotFoundError:
            return None
        return json.loads(text)

    def _open_ledger(self) -> int:
        try:
            descriptor = os.open(
                str(self.ledger_path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            )
        except FileNotFoundError:
            raise
        except OSError as exc:
            raise PathSafetyError("unsafe ledger file") from exc
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            os.close(descriptor)
            raise PathSafetyError("unsafe ledger file")
        return descriptor

    def _ledger_size(self) -> Optional[int]:
        try:
            descriptor = self._open_ledger()
        except FileNotFoundError:
            return None
        try:
            return os.fstat(descriptor).st_size
        finally:
            os.close(descriptor)

    def _reverse_lines(self) -> Iterator[bytes]:
        descriptor = self._open_ledger()
        try:
            position = os.fstat(descriptor).st_size
            buffer = b""
            while position > 0:
                size = min(65_536, position)
                position -= size
                chunk = os.pread(descriptor, size, position)
                buffer = chunk + buffer
                lines = buffer.split(b"\n")
                buffer = lines[0]
                for line in reversed(lines[1:]):
                    if line:
                        if len(line) > MAX_LEDGER_EVENT_BYTES:
                            raise LedgerLimitError("ledger event exceeds its limit")
                        yield line
            if buffer:
                if len(buffer) > MAX_LEDGER_EVENT_BYTES:
                    raise LedgerLimitError("ledger event exceeds its limit")
                yield buffer
        finally:
            os.close(descriptor)

    def _ledger_summary(self) -> Tuple[int, Optional[str]]:
        try:
            descriptor = self._open_ledger()
        except FileNotFoundError:
            return 0, None
        count = 0
        last_hash = None
        with os.fdopen(descriptor, "rb", closefd=True) as handle:
            if os.fstat(handle.fileno()).st_size > MAX_LEDGER_BYTES:
                raise LedgerLimitError("ledger size limit has been exceeded")
            for raw in handle:
                if not raw.strip():
                    continue
                if len(raw) > MAX_LEDGER_EVENT_BYTES + 1:
                    raise LedgerLimitError("ledger event exceeds its limit")
                event = json.loads(raw)
                count += 1
                last_hash = event["receipt_hash"]
                if count > MAX_LEDGER_EVENTS:
                    raise LedgerLimitError("ledger event limit has been exceeded")
        return count, last_hash

    def _load_ledger_meta(self) -> Tuple[int, Optional[str]]:
        size = self._ledger_size()
        if size is None:
            return 0, None
        if size > MAX_LEDGER_BYTES:
            raise LedgerLimitError("ledger size limit has been exceeded")
        newest = next(self._reverse_lines(), None)
        newest_hash = json.loads(newest)["receipt_hash"] if newest else None
        try:
            meta = json.loads(self._read_internal_text("ledger-meta.json"))
            if meta.get("bytes") == size and meta.get("last_receipt_hash") == newest_hash:
                return int(meta["events"]), newest_hash
        except (FileNotFoundError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            pass
        return self._ledger_summary()

    def append_event(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        with self.exclusive_lock():
            self.ensure_internal()
            count, previous_hash = self._load_ledger_meta()
            if count >= MAX_LEDGER_EVENTS:
                raise LedgerLimitError("ledger event limit has been reached")
            event = {
                "event_id": str(uuid.uuid4()),
                "timestamp": utc_now(),
                "type": event_type,
                "data": data,
                "previous_receipt_hash": previous_hash,
            }
            event["receipt_hash"] = hashlib.sha256(canonical_json(event).encode("utf-8")).hexdigest()
            encoded = (canonical_json(event) + "\n").encode("utf-8")
            if len(encoded) > MAX_LEDGER_EVENT_BYTES:
                raise LedgerLimitError("ledger event exceeds its limit")
            current_size = self._ledger_size() or 0
            if current_size + len(encoded) > MAX_LEDGER_BYTES:
                raise LedgerLimitError("ledger size limit would be exceeded")
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(str(self.ledger_path), flags, 0o600)
            try:
                os.fchmod(descriptor, 0o600)
                _write_all(descriptor, encoded)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            self._atomic_internal_text(
                "ledger-meta.json",
                json.dumps(
                    {
                        "bytes": current_size + len(encoded),
                        "events": count + 1,
                        "last_receipt_hash": event["receipt_hash"],
                    },
                    sort_keys=True,
                )
                + "\n",
            )
            return event

    def read_events(self, limit: Optional[int] = None, newest_first: bool = False) -> List[Dict[str, Any]]:
        size = self._ledger_size()
        if size is None:
            return []
        if size > MAX_LEDGER_BYTES:
            raise LedgerLimitError("ledger size limit has been exceeded")
        if limit is not None and limit < 0:
            raise ValueError("event limit cannot be negative")
        if limit == 0:
            return []
        if newest_first and limit is not None:
            events = []
            for raw in self._reverse_lines():
                events.append(json.loads(raw))
                if len(events) == limit:
                    break
            return events
        events = []
        descriptor = self._open_ledger()
        with os.fdopen(descriptor, "r", encoding="utf-8", closefd=True) as handle:
            for line in handle:
                if line.strip():
                    events.append(json.loads(line))
                    if limit is not None and not newest_first and len(events) == limit:
                        break
        if newest_first:
            events.reverse()
        return events
