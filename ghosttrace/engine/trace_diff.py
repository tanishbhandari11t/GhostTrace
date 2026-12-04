"""Compare two GhostTrace sessions and locate the first meaningful divergence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ghosttrace.engine.trace_aligner import AlignmentResult, CallStep, TraceAligner
from ghosttrace.runtime.events import EventType, TraceEvent
from ghosttrace.storage.sessions import SessionMeta


# Minimum match ratio before we refuse to invent a divergence.
_MIN_MATCH_RATIO = 0.35


@dataclass
class ValueDiff:
    name: str
    value_a: Any
    value_b: Any
    function: str | None = None


@dataclass
class Divergence:
    kind: str  # value_change | call_added | call_removed | return_type_change | structure
    function: str | None
    file: str | None
    line: int | None
    event_a: int | None
    event_b: int | None
    detail: str
    values: list[ValueDiff] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


@dataclass
class TraceDiffReport:
    session_a: str
    session_b: str
    status_a: str
    status_b: str
    conclusive: bool
    reason: str
    matched_functions: int
    added_calls: int
    removed_calls: int
    changed_values: int
    match_ratio: float
    first_divergence: Divergence | None = None
    value_diffs: list[ValueDiff] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_a": self.session_a,
            "session_b": self.session_b,
            "status_a": self.status_a,
            "status_b": self.status_b,
            "conclusive": self.conclusive,
            "reason": self.reason,
            "matched_functions": self.matched_functions,
            "added_calls": self.added_calls,
            "removed_calls": self.removed_calls,
            "changed_values": self.changed_values,
            "match_ratio": self.match_ratio,
            "first_divergence": self.first_divergence.to_dict() if self.first_divergence else None,
            "value_diffs": [asdict(v) for v in self.value_diffs],
            "notes": self.notes,
        }


def _return_types(events: list[TraceEvent]) -> dict[int, str]:
    """Map call event_id -> return_type from the matching FUNCTION_RETURN."""
    # Return events carry parent_event_id = the call's event_id in our tracer.
    out: dict[int, str] = {}
    for event in events:
        if event.event_type != EventType.FUNCTION_RETURN:
            continue
        if event.parent_event_id is None:
            continue
        rt = event.payload.get("return_type")
        if isinstance(rt, str):
            out[event.parent_event_id] = rt
    return out


def _vars_by_function(snapshots: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """function -> {var_name: value} using last snapshot for that function."""
    out: dict[str, dict[str, Any]] = {}
    for snap in snapshots:
        fn = snap.get("function") or "<unknown>"
        bucket = out.setdefault(fn, {})
        for var in snap.get("variables", []):
            if var.get("skipped") or var.get("redacted"):
                continue
            name = var.get("name")
            if not name or str(name).startswith("@"):  # pytest assert rewrite noise
                continue
            bucket[str(name)] = var.get("value")
    return out


def _compare_vars(
    fn: str,
    vars_a: dict[str, Any],
    vars_b: dict[str, Any],
) -> list[ValueDiff]:
    diffs: list[ValueDiff] = []
    names = sorted(set(vars_a) | set(vars_b))
    for name in names:
        if name not in vars_a or name not in vars_b:
            continue
        if vars_a[name] != vars_b[name]:
            diffs.append(
                ValueDiff(name=name, value_a=vars_a[name], value_b=vars_b[name], function=fn)
            )
    return diffs


class TraceDiffEngine:
    """Diff two recorded sessions."""

    def __init__(self, *, min_match_ratio: float = _MIN_MATCH_RATIO) -> None:
        self.aligner = TraceAligner()
        self.min_match_ratio = min_match_ratio

    def compare(
        self,
        *,
        meta_a: SessionMeta,
        meta_b: SessionMeta,
        events_a: list[TraceEvent],
        events_b: list[TraceEvent],
        snapshots_a: list[dict[str, Any]] | None = None,
        snapshots_b: list[dict[str, Any]] | None = None,
    ) -> TraceDiffReport:
        snapshots_a = snapshots_a or []
        snapshots_b = snapshots_b or []
        notes: list[str] = []

        alignment = self.aligner.align(events_a, events_b)
        returns_a = _return_types(events_a)
        returns_b = _return_types(events_b)
        vars_a = _vars_by_function(snapshots_a)
        vars_b = _vars_by_function(snapshots_b)

        # Global value diffs for functions seen on both sides.
        value_diffs: list[ValueDiff] = []
        for fn in sorted(set(vars_a) & set(vars_b)):
            value_diffs.extend(_compare_vars(fn, vars_a[fn], vars_b[fn]))

        if alignment.sequence_a_len == 0 and alignment.sequence_b_len == 0:
            return TraceDiffReport(
                session_a=meta_a.session_id,
                session_b=meta_b.session_id,
                status_a=meta_a.status,
                status_b=meta_b.status,
                conclusive=False,
                reason="comparison inconclusive: neither session has function_call events",
                matched_functions=0,
                added_calls=0,
                removed_calls=0,
                changed_values=len(value_diffs),
                match_ratio=0.0,
                value_diffs=value_diffs,
                notes=["No call events to align."],
            )

        if alignment.match_ratio < self.min_match_ratio:
            return TraceDiffReport(
                session_a=meta_a.session_id,
                session_b=meta_b.session_id,
                status_a=meta_a.status,
                status_b=meta_b.status,
                conclusive=False,
                reason=(
                    f"comparison inconclusive: match ratio {alignment.match_ratio:.2f} "
                    f"below threshold {self.min_match_ratio:.2f}"
                ),
                matched_functions=alignment.matched,
                added_calls=alignment.added,
                removed_calls=alignment.removed,
                changed_values=len(value_diffs),
                match_ratio=alignment.match_ratio,
                value_diffs=value_diffs,
                notes=[
                    "Traces could not be reliably aligned. "
                    "They may be nondeterministic or from different code paths."
                ],
            )

        first = self._find_first_divergence(
            alignment,
            returns_a=returns_a,
            returns_b=returns_b,
            vars_a=vars_a,
            vars_b=vars_b,
        )

        # Prefer a value-level divergence when structure matches but locals differ.
        if first is None and value_diffs:
            vd = value_diffs[0]
            first = Divergence(
                kind="value_change",
                function=vd.function,
                file=None,
                line=None,
                event_a=None,
                event_b=None,
                detail=f"{vd.name} changed: {vd.value_a!r} → {vd.value_b!r}",
                values=[vd],
            )
            notes.append("Call structure matched; divergence found in captured locals.")

        # Outcome-only divergence (e.g. pass vs fail with identical call shape and
        # no overlapping snapshots — common when snapshots are failure-only).
        if first is None and meta_a.status != meta_b.status:
            exc_b = next(
                (e for e in events_b if e.event_type == EventType.EXCEPTION),
                None,
            )
            detail = f"session status {meta_a.status} → {meta_b.status}"
            if exc_b is not None:
                et = exc_b.payload.get("exception_type", "Exception")
                detail += f"; B raised {et}"
            first = Divergence(
                kind="outcome",
                function=exc_b.function if exc_b else None,
                file=exc_b.file if exc_b else None,
                line=exc_b.line if exc_b else None,
                event_a=None,
                event_b=exc_b.event_id if exc_b else None,
                detail=detail,
            )
            notes.append(
                "Call sequences aligned; divergence is in session outcome. "
                "Capture overlapping snapshots (or use --ghosttrace-keep-passed) "
                "for value-level diffs."
            )

        if first is None:
            notes.append("No meaningful divergence found in aligned calls or captured values.")
            reason = "no meaningful divergence detected"
            conclusive = True
        else:
            reason = first.detail
            conclusive = True
            notes.append(
                "First meaningful divergence is evidence-backed from aligned events/values."
            )

        return TraceDiffReport(
            session_a=meta_a.session_id,
            session_b=meta_b.session_id,
            status_a=meta_a.status,
            status_b=meta_b.status,
            conclusive=conclusive,
            reason=reason,
            matched_functions=alignment.matched,
            added_calls=alignment.added,
            removed_calls=alignment.removed,
            changed_values=len(value_diffs),
            match_ratio=round(alignment.match_ratio, 4),
            first_divergence=first,
            value_diffs=value_diffs,
            notes=notes,
        )

    def _find_first_divergence(
        self,
        alignment: AlignmentResult,
        *,
        returns_a: dict[int, str],
        returns_b: dict[int, str],
        vars_a: dict[str, dict[str, Any]],
        vars_b: dict[str, dict[str, Any]],
    ) -> Divergence | None:
        for pair in alignment.pairs:
            if pair.status == "removed":
                step = pair.step_a
                assert step is not None
                return Divergence(
                    kind="call_removed",
                    function=step.function,
                    file=step.file,
                    line=step.line,
                    event_a=step.event_id,
                    event_b=None,
                    detail=f"Call present in A but missing in B: {step.function}()",
                )
            if pair.status == "added":
                step = pair.step_b
                assert step is not None
                return Divergence(
                    kind="call_added",
                    function=step.function,
                    file=step.file,
                    line=step.line,
                    event_a=None,
                    event_b=step.event_id,
                    detail=f"Call present in B but missing in A: {step.function}()",
                )

            # Matched call — compare returns and locals.
            assert pair.step_a and pair.step_b
            a, b = pair.step_a, pair.step_b
            rt_a = returns_a.get(a.event_id)
            rt_b = returns_b.get(b.event_id)
            if rt_a and rt_b and rt_a != rt_b:
                return Divergence(
                    kind="return_type_change",
                    function=a.function,
                    file=b.file or a.file,
                    line=b.line or a.line,
                    event_a=a.event_id,
                    event_b=b.event_id,
                    detail=f"{a.function}() return type {rt_a} → {rt_b}",
                )

            local_diffs = _compare_vars(
                a.function,
                vars_a.get(a.function, {}),
                vars_b.get(b.function, {}),
            )
            if local_diffs:
                # Prefer money/result-ish names as "first" within this frame.
                priority = {"total", "discount", "balance", "result", "new_balance", "amount"}
                local_diffs.sort(key=lambda d: (0 if d.name in priority else 1, d.name))
                top = local_diffs[0]
                return Divergence(
                    kind="value_change",
                    function=a.function,
                    file=b.file or a.file,
                    line=b.line or a.line,
                    event_a=a.event_id,
                    event_b=b.event_id,
                    detail=f"{top.name} in {a.function}(): {top.value_a!r} → {top.value_b!r}",
                    values=local_diffs,
                )

        return None
