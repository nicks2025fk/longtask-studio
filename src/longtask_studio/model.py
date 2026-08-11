"""Strict declarative task contract for Longtask Studio."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List


class SpecError(ValueError):
    """Raised when a task packet violates the closed schema."""


ALLOWED_STEP_KINDS = {
    "write_artifact",
    "append_artifact",
    "simulate_research",
    "simulate_coding",
    "fail_once",
}
ALLOWED_ACCEPTANCE_TYPES = {"artifact_exists", "contains", "min_bytes"}
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def _require_dict(value: Any, label: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise SpecError("%s must be an object" % label)
    return value


def _closed(data: Dict[str, Any], allowed: set, label: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise SpecError("%s has unknown fields: %s" % (label, ", ".join(unknown)))


def _text(value: Any, label: str, limit: int = 500) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SpecError("%s must be a non-empty string" % label)
    if len(value) > limit:
        raise SpecError("%s exceeds %d characters" % (label, limit))
    return value.strip()


def _identifier(value: Any, label: str) -> str:
    value = _text(value, label, 64)
    if not ID_PATTERN.fullmatch(value):
        raise SpecError("%s must match %s" % (label, ID_PATTERN.pattern))
    return value


def _positive_int(value: Any, label: str, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value > maximum:
        raise SpecError("%s must be an integer from 1 to %d" % (label, maximum))
    return value


@dataclass(frozen=True)
class Budgets:
    max_steps: int
    max_units: int
    max_seconds: int

    @classmethod
    def from_dict(cls, raw: Any) -> "Budgets":
        data = _require_dict(raw, "budgets")
        _closed(data, {"max_steps", "max_units", "max_seconds"}, "budgets")
        return cls(
            max_steps=_positive_int(data.get("max_steps"), "budgets.max_steps", 1000),
            max_units=_positive_int(data.get("max_units"), "budgets.max_units", 1_000_000),
            max_seconds=_positive_int(data.get("max_seconds"), "budgets.max_seconds", 604_800),
        )


@dataclass(frozen=True)
class StepSpec:
    id: str
    title: str
    kind: str
    units: int
    requires_approval: bool
    params: Dict[str, Any]

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> "StepSpec":
        data = _require_dict(raw, "steps[%d]" % index)
        _closed(
            data,
            {"id", "title", "kind", "units", "requires_approval", "params"},
            "steps[%d]" % index,
        )
        kind = _text(data.get("kind"), "steps[%d].kind" % index, 40)
        if kind not in ALLOWED_STEP_KINDS:
            raise SpecError("unsupported step kind: %s" % kind)
        approval = data.get("requires_approval")
        if not isinstance(approval, bool):
            raise SpecError("steps[%d].requires_approval must be boolean" % index)
        params = _require_dict(data.get("params"), "steps[%d].params" % index)
        _validate_params(kind, params, index)
        return cls(
            id=_identifier(data.get("id"), "steps[%d].id" % index),
            title=_text(data.get("title"), "steps[%d].title" % index, 160),
            kind=kind,
            units=_positive_int(data.get("units"), "steps[%d].units" % index, 100_000),
            requires_approval=approval,
            params=dict(params),
        )


def _validate_params(kind: str, params: Dict[str, Any], index: int) -> None:
    label = "steps[%d].params" % index
    if kind in {"write_artifact", "append_artifact", "fail_once"}:
        allowed = {"path", "content"}
        required = allowed
    elif kind == "simulate_research":
        allowed = {"path", "question", "sources", "findings"}
        required = allowed
    else:
        allowed = {"path", "language", "summary", "tests"}
        required = allowed
    _closed(params, allowed, label)
    missing = sorted(required - set(params))
    if missing:
        raise SpecError("%s missing fields: %s" % (label, ", ".join(missing)))
    _text(params.get("path"), "%s.path" % label, 240)
    for key, value in params.items():
        if key == "path":
            continue
        if key in {"sources", "findings", "tests"}:
            if not isinstance(value, list) or not value or len(value) > 50:
                raise SpecError("%s.%s must be a non-empty list of at most 50 strings" % (label, key))
            for item in value:
                _text(item, "%s.%s item" % (label, key), 2000)
        else:
            _text(value, "%s.%s" % (label, key), 20_000)


@dataclass(frozen=True)
class AcceptanceSpec:
    id: str
    type: str
    path: str
    value: Any = None

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> "AcceptanceSpec":
        data = _require_dict(raw, "acceptance[%d]" % index)
        _closed(data, {"id", "type", "path", "value"}, "acceptance[%d]" % index)
        check_type = _text(data.get("type"), "acceptance[%d].type" % index, 40)
        if check_type not in ALLOWED_ACCEPTANCE_TYPES:
            raise SpecError("unsupported acceptance type: %s" % check_type)
        value = data.get("value")
        if check_type == "contains":
            value = _text(value, "acceptance[%d].value" % index, 5000)
        if check_type == "min_bytes":
            value = _positive_int(value, "acceptance[%d].value" % index, 100_000_000)
        return cls(
            id=_identifier(data.get("id"), "acceptance[%d].id" % index),
            type=check_type,
            path=_text(data.get("path"), "acceptance[%d].path" % index, 240),
            value=value,
        )


@dataclass(frozen=True)
class TaskSpec:
    schema_version: int
    id: str
    title: str
    target_user: str
    outcome: str
    budgets: Budgets
    steps: List[StepSpec]
    acceptance: List[AcceptanceSpec]

    @classmethod
    def from_dict(cls, raw: Any) -> "TaskSpec":
        data = _require_dict(raw, "task")
        _closed(
            data,
            {"schema_version", "id", "title", "target_user", "outcome", "budgets", "steps", "acceptance"},
            "task",
        )
        if data.get("schema_version") != 1:
            raise SpecError("schema_version must be 1")
        raw_steps = data.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps or len(raw_steps) > 1000:
            raise SpecError("steps must be a non-empty list of at most 1000 entries")
        steps = [StepSpec.from_dict(item, index) for index, item in enumerate(raw_steps)]
        step_ids = [step.id for step in steps]
        if len(set(step_ids)) != len(step_ids):
            raise SpecError("step ids must be unique")
        raw_acceptance = data.get("acceptance")
        if not isinstance(raw_acceptance, list) or not raw_acceptance or len(raw_acceptance) > 100:
            raise SpecError("acceptance must be a non-empty list of at most 100 entries")
        acceptance = [AcceptanceSpec.from_dict(item, index) for index, item in enumerate(raw_acceptance)]
        budgets = Budgets.from_dict(data.get("budgets"))
        if len(steps) > budgets.max_steps:
            raise SpecError("task has more steps than budgets.max_steps")
        return cls(
            schema_version=1,
            id=_identifier(data.get("id"), "task.id"),
            title=_text(data.get("title"), "task.title", 160),
            target_user=_text(data.get("target_user"), "task.target_user", 160),
            outcome=_text(data.get("outcome"), "task.outcome", 1000),
            budgets=budgets,
            steps=steps,
            acceptance=acceptance,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "title": self.title,
            "target_user": self.target_user,
            "outcome": self.outcome,
            "budgets": vars(self.budgets),
            "steps": [vars(step) for step in self.steps],
            "acceptance": [vars(check) for check in self.acceptance],
        }
