"""Align two execution traces for differential comparison.

v0.1 strategy (deterministic, constrained):
1. Extract ordered function_call sequences with occurrence indices.
2. Align with longest-common-subsequence on function identity.
3. Report matched / added / removed calls with event references.

Nondeterministic or concurrent traces may be marked inconclusive by the
diff engine when match confidence is too low.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ghosttrace.runtime.events import EventType, TraceEvent


@dataclass(frozen=True)
class CallStep:
    """One function_call in an execution sequence."""

    index: int  # position in the call sequence (0-based)
    event_id: int
    function: str
    file: str | None
    line: int | None
    parent_event_id: int | None
    occurrence: int  # nth call of this function name in the sequence


@dataclass
class AlignedPair:
    """One step in the aligned view of two traces."""

    step_a: CallStep | None
    step_b: CallStep | None

    @property
    def status(self) -> str:
        if self.step_a and self.step_b:
            return "match"
        if self.step_a and not self.step_b:
            return "removed"  # present in A, missing in B
        if self.step_b and not self.step_a:
            return "added"  # present in B, missing in A
        return "empty"


@dataclass
class AlignmentResult:
    pairs: list[AlignedPair] = field(default_factory=list)
    matched: int = 0
    added: int = 0
    removed: int = 0
    sequence_a_len: int = 0
    sequence_b_len: int = 0

    @property
    def match_ratio(self) -> float:
        denom = max(self.sequence_a_len, self.sequence_b_len, 1)
        return self.matched / denom


def extract_call_sequence(events: list[TraceEvent]) -> list[CallStep]:
    """Build an ordered call sequence from trace events."""
    counts: dict[str, int] = {}
    steps: list[CallStep] = []
    for event in events:
        if event.event_type != EventType.FUNCTION_CALL:
            continue
        name = event.function or "<unknown>"
        # Skip noisy interpreter / comprehension helpers for alignment stability.
        if name in {"<genexpr>", "<listcomp>", "<dictcomp>", "<setcomp>", "<lambda>"}:
            continue
        occurrence = counts.get(name, 0)
        counts[name] = occurrence + 1
        steps.append(
            CallStep(
                index=len(steps),
                event_id=event.event_id,
                function=name,
                file=event.file,
                line=event.line,
                parent_event_id=event.parent_event_id,
                occurrence=occurrence,
            )
        )
    return steps


def _identity(step: CallStep) -> tuple[str, int]:
    """Alignment key: function name + occurrence index."""
    return (step.function, step.occurrence)


def align_calls(seq_a: list[CallStep], seq_b: list[CallStep]) -> AlignmentResult:
    """LCS-based alignment of two call sequences."""
    n, m = len(seq_a), len(seq_b)
    # dp[i][j] = LCS length of seq_a[:i], seq_b[:j]
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if _identity(seq_a[i - 1]) == _identity(seq_b[j - 1]):
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    pairs_rev: list[AlignedPair] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and _identity(seq_a[i - 1]) == _identity(seq_b[j - 1]):
            pairs_rev.append(AlignedPair(seq_a[i - 1], seq_b[j - 1]))
            i -= 1
            j -= 1
        elif j > 0 and (i == 0 or dp[i][j - 1] >= dp[i - 1][j]):
            pairs_rev.append(AlignedPair(None, seq_b[j - 1]))
            j -= 1
        else:
            pairs_rev.append(AlignedPair(seq_a[i - 1], None))
            i -= 1

    pairs = list(reversed(pairs_rev))
    matched = sum(1 for p in pairs if p.status == "match")
    added = sum(1 for p in pairs if p.status == "added")
    removed = sum(1 for p in pairs if p.status == "removed")
    return AlignmentResult(
        pairs=pairs,
        matched=matched,
        added=added,
        removed=removed,
        sequence_a_len=n,
        sequence_b_len=m,
    )


class TraceAligner:
    """Public facade used by TraceDiffEngine."""

    def extract(self, events: list[TraceEvent]) -> list[CallStep]:
        return extract_call_sequence(events)

    def align(self, events_a: list[TraceEvent], events_b: list[TraceEvent]) -> AlignmentResult:
        return align_calls(extract_call_sequence(events_a), extract_call_sequence(events_b))
