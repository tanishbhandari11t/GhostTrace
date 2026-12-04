"""Runtime event model — the atomic unit of GhostTrace evidence."""

from __future__ import annotations

import itertools
import time
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EventType(str, Enum):
    """Supported runtime event kinds for v0.1."""

    FUNCTION_CALL = "function_call"
    FUNCTION_RETURN = "function_return"
    EXCEPTION = "exception"
    LINE = "line"
    SNAPSHOT = "snapshot"
    TEST_START = "test_start"
    TEST_PASS = "test_pass"
    TEST_FAIL = "test_fail"
    SESSION_START = "session_start"
    SESSION_END = "session_end"


_event_id_counter = itertools.count(1)


def next_event_id() -> int:
    """Allocate a monotonically increasing event ID within a process."""
    return next(_event_id_counter)


def reset_event_id_counter(start: int = 1) -> None:
    """Reset the event ID counter — test helper only."""
    global _event_id_counter
    _event_id_counter = itertools.count(start)


def new_session_id() -> str:
    """Generate a short unique session identifier."""
    return f"gt_{uuid4().hex[:8]}"


class TraceEvent(BaseModel):
    """Normalized execution event recorded by GhostTrace."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    event_id: int = Field(default_factory=next_event_id, ge=1)
    session_id: str = Field(min_length=1)
    event_type: EventType
    timestamp_ns: int = Field(default_factory=time.perf_counter_ns, ge=0)
    process_id: int | None = None
    thread_id: int | None = None
    function: str | None = None
    file: str | None = None
    line: int | None = Field(default=None, ge=0)
    parent_event_id: int | None = Field(default=None, ge=1)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("session_id")
    @classmethod
    def _session_id_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("session_id must not be blank")
        return stripped

    @field_validator("payload", mode="before")
    @classmethod
    def _payload_must_be_mapping(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("payload must be a dict")
        return value

    def to_json(self) -> str:
        """Serialize to a compact JSON string suitable for JSONL."""
        return self.model_dump_json()

    @classmethod
    def from_json(cls, data: str) -> TraceEvent:
        """Deserialize from a JSON string."""
        return cls.model_validate_json(data)

    def to_dict(self) -> dict[str, Any]:
        """Return a plain dict with enum values as strings."""
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TraceEvent:
        """Validate and construct from a plain dict."""
        return cls.model_validate(data)
