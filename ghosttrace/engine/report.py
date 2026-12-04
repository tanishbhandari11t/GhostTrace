"""Investigation reports — evidence summary for CLI / agents.

Heuristics are labeled explicitly. GhostTrace never presents a heuristic as a
proven root cause.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from ghosttrace.engine.call_tree import CallTreeBuilder
from ghosttrace.engine.exception_analyzer import (
    ExceptionAnalyzer,
    FailureContext,
    FailureKind,
)
from ghosttrace.runtime.events import EventType, TraceEvent
from ghosttrace.storage.sessions import SessionMeta


class FindingConfidence(str, Enum):
    EVIDENCE = "evidence"  # Directly observed in the recording
    HEURISTIC = "heuristic"  # Pattern match — not proven


@dataclass
class SuspiciousValue:
    name: str
    value: Any
    reason: str
    confidence: FindingConfidence = FindingConfidence.HEURISTIC
    function: str | None = None
    file: str | None = None
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InvestigationReport:
    session_id: str
    status: str
    exit_code: int | None
    target: str
    event_count: int
    snapshot_count: int
    failure: FailureContext
    call_chain: list[str] = field(default_factory=list)
    call_tree_text: str = ""
    variables: list[dict[str, Any]] = field(default_factory=list)
    suspicious: list[SuspiciousValue] = field(default_factory=list)
    recent_events: list[dict[str, Any]] = field(default_factory=list)
    session_path: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "status": self.status,
            "exit_code": self.exit_code,
            "target": self.target,
            "event_count": self.event_count,
            "snapshot_count": self.snapshot_count,
            "failure": {
                "kind": self.failure.kind.value,
                "exception_type": self.failure.exception_type,
                "message": self.failure.message,
                "file": self.failure.file,
                "line": self.failure.line,
                "function": self.failure.function,
                "location": self.failure.location,
                "event_id": self.failure.event_id,
                "uncaught": self.failure.uncaught,
                "call_chain": self.failure.call_chain,
            },
            "call_chain": self.call_chain,
            "call_tree_text": self.call_tree_text,
            "variables": self.variables,
            "suspicious": [s.to_dict() for s in self.suspicious],
            "recent_events": self.recent_events,
            "session_path": self.session_path,
            "notes": self.notes,
        }


def _flatten_snapshot_vars(snapshots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer the most recent snapshot frames; keep provenance."""
    out: list[dict[str, Any]] = []
    for snap in snapshots:
        for var in snap.get("variables", []):
            if var.get("skipped") and var.get("reason") in {"refused_type", "unsafe_type"}:
                continue
            out.append(
                {
                    "name": var.get("name"),
                    "value": var.get("value"),
                    "redacted": var.get("redacted", False),
                    "truncated": var.get("truncated", False),
                    "function": snap.get("function"),
                    "file": snap.get("file"),
                    "line": snap.get("line"),
                    "snapshot_id": snap.get("snapshot_id"),
                }
            )
    return out


def _is_number(value: Any) -> bool:
    return type(value) in (int, float) and not isinstance(value, bool)


def find_suspicious_values(variables: list[dict[str, Any]]) -> list[SuspiciousValue]:
    """Flag values that often correlate with failures. Always heuristic."""
    findings: list[SuspiciousValue] = []
    seen: set[tuple[str, str | None]] = set()

    for var in variables:
        name = str(var.get("name") or "")
        value = var.get("value")
        if var.get("redacted"):
            continue
        key = (name, var.get("function"))
        if key in seen:
            continue

        reason: str | None = None
        if _is_number(value) and value < 0 and name.lower() in {
            "total",
            "balance",
            "amount",
            "new_balance",
            "price",
            "subtotal",
            "sum",
            "count",
            "qty",
            "quantity",
            "remaining",
        }:
            reason = f"negative {name} often indicates an invalid money/quantity state"
        elif value is None and name.lower() in {"result", "user", "data", "response", "item"}:
            reason = f"{name} is None near failure"
        elif value == "" and name.lower() in {"result", "token", "id", "name"}:
            reason = f"{name} is an empty string"
        elif _is_number(value) and value == 0 and name.lower() in {
            "total",
            "balance",
            "count",
            "remaining",
            "available",
        }:
            reason = f"{name} is zero near failure"

        # Discount > subtotal style pairing within same frame.
        if reason is None and name.lower() == "discount" and _is_number(value):
            subtotal = next(
                (
                    v.get("value")
                    for v in variables
                    if v.get("name") == "subtotal"
                    and v.get("function") == var.get("function")
                    and _is_number(v.get("value"))
                ),
                None,
            )
            if subtotal is not None and value > subtotal:
                reason = "discount exceeds subtotal (observed values)"

        if reason is None:
            continue

        seen.add(key)
        findings.append(
            SuspiciousValue(
                name=name,
                value=value,
                reason=reason,
                confidence=FindingConfidence.HEURISTIC,
                function=var.get("function"),
                file=var.get("file"),
                line=var.get("line"),
            )
        )
    return findings


def _event_summary(event: TraceEvent) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "event_id": event.event_id,
        "type": event.event_type.value,
        "function": event.function,
        "file": Path(event.file).name if event.file else None,
        "line": event.line,
    }
    if event.event_type == EventType.EXCEPTION:
        summary["exception_type"] = event.payload.get("exception_type")
        summary["message"] = event.payload.get("exception_message")
    elif event.event_type == EventType.FUNCTION_RETURN:
        summary["return_type"] = event.payload.get("return_type")
    elif event.event_type == EventType.SNAPSHOT:
        summary["variables"] = event.payload.get("variable_count")
    return summary


class ReportBuilder:
    """Assemble an InvestigationReport from a stored session."""

    def __init__(self) -> None:
        self._analyzer = ExceptionAnalyzer()
        self._trees = CallTreeBuilder()

    def build(
        self,
        *,
        meta: SessionMeta,
        events: list[TraceEvent],
        snapshots: list[dict[str, Any]],
        session_dir: Path | str,
    ) -> InvestigationReport:
        failure = self._analyzer.analyze(events)
        roots = self._trees.build(events)
        tree_text = "\n".join(r.render() for r in roots) if roots else ""
        variables = _flatten_snapshot_vars(snapshots)
        suspicious = find_suspicious_values(variables)
        recent = [
            _event_summary(e) for e in self._analyzer.recent_before_failure(events)
        ]

        notes: list[str] = []
        if failure.kind == FailureKind.ASSERTION_FAILURE:
            notes.append(
                "Classified as an assertion failure (test/invariant), not an unexpected crash."
            )
        elif failure.kind == FailureKind.PYTHON_EXCEPTION:
            notes.append("Classified as a Python exception raised during execution.")
        if suspicious:
            notes.append(
                "Suspicious values are heuristics based on captured locals — "
                "not proven root causes."
            )
        if failure.kind == FailureKind.NONE and meta.status == "ok":
            notes.append("Session completed without a recorded failure.")

        return InvestigationReport(
            session_id=meta.session_id,
            status=meta.status,
            exit_code=meta.exit_code,
            target=meta.target,
            event_count=len(events),
            snapshot_count=len(snapshots),
            failure=failure,
            call_chain=failure.call_chain,
            call_tree_text=tree_text,
            variables=variables,
            suspicious=suspicious,
            recent_events=recent,
            session_path=str(session_dir),
            notes=notes,
        )
