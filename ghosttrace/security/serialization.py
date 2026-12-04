"""Bounded, type-aware serialization — never execute user object code.

Hard rules:
- Exact builtin types only (subclasses refused — their __iter__/__getitem__
  can run arbitrary code).
- No repr(), str() on user objects, getattr, property access, or __dict__ walks.
- Secret names and secret-shaped string values are redacted before return.
- os.environ is refused by identity even under a benign variable name.
- Size / depth / collection bounds are always enforced.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from ghosttrace.security.redaction import (
    REDACTED,
    is_secret_name,
    looks_like_secret_value,
    scrub_text,
)

DEFAULT_MAX_STRING = 256
DEFAULT_MAX_COLLECTION = 32
DEFAULT_MAX_DEPTH = 3
DEFAULT_MAX_BYTES = 4_096
DEFAULT_MAX_SNAPSHOT_BYTES = 32_768

# Only these exact types are walked. Subclasses are unsafe.
_EXACT_SCALARS = (type(None), bool, int, float)
_EXACT_STR = str
_EXACT_BYTES = bytes
_EXACT_LIST = list
_EXACT_TUPLE = tuple
_EXACT_DICT = dict
_EXACT_SET = set
_EXACT_FROZENSET = frozenset


@dataclass(frozen=True)
class SnapshotLimits:
    max_string_length: int = DEFAULT_MAX_STRING
    max_collection_items: int = DEFAULT_MAX_COLLECTION
    max_depth: int = DEFAULT_MAX_DEPTH
    max_value_bytes: int = DEFAULT_MAX_BYTES
    max_snapshot_bytes: int = DEFAULT_MAX_SNAPSHOT_BYTES


@dataclass
class SerializeResult:
    value: Any
    truncated: bool = False
    redacted: bool = False
    skipped: bool = False
    reason: str | None = None
    approx_bytes: int = 0


def _truncate_string(s: str, limit: int) -> tuple[str, bool]:
    if len(s) <= limit:
        return s, False
    return s[:limit] + f"…(+{len(s) - limit} chars)", True


def _type_tag(obj: object) -> dict[str, str]:
    """Type label using only the class object — never instances methods."""
    cls = type(obj)
    # type.__module__ / type.__qualname__ are descriptors on the class, not the instance.
    return {"__type__": f"{cls.__module__}.{cls.__qualname__}"}


def _refuse(reason: str, obj: object) -> SerializeResult:
    tag = _type_tag(obj)
    tag["__skipped__"] = reason
    return SerializeResult(value=tag, skipped=True, reason=reason, approx_bytes=64)


def _is_environ(value: object) -> bool:
    """Detect process environment mappings without iterating them."""
    if value is os.environ:
        return True
    # os.environb on some platforms
    environb = getattr(os, "environb", None)
    if environb is not None and value is environb:
        return True
    return False


def safe_serialize(
    value: Any,
    *,
    name: str | None = None,
    limits: SnapshotLimits | None = None,
    _depth: int = 0,
) -> SerializeResult:
    """Convert *value* to a JSON-safe structure without invoking user code."""
    limits = limits or SnapshotLimits()

    if name is not None and is_secret_name(name):
        return SerializeResult(value=REDACTED, redacted=True, approx_bytes=len(REDACTED))

    if _is_environ(value):
        return SerializeResult(
            value=REDACTED,
            redacted=True,
            skipped=True,
            reason="environ_blocked",
            approx_bytes=len(REDACTED),
        )

    if _depth > limits.max_depth:
        return SerializeResult(
            value={"__truncated__": "max_depth", **_type_tag(value)},
            truncated=True,
            reason="max_depth",
            approx_bytes=64,
        )

    value_type = type(value)

    # Exact scalars only — no int subclasses (numpy, custom), no bool mishandling.
    if value_type in _EXACT_SCALARS:
        encoded = value
        size = len(str(encoded)) if encoded is not None else 4
        if size > limits.max_value_bytes:
            return SerializeResult(
                value={"__truncated__": "max_value_bytes", **_type_tag(value)},
                truncated=True,
                reason="max_value_bytes",
                approx_bytes=64,
            )
        return SerializeResult(value=encoded, approx_bytes=size)

    if value_type is _EXACT_STR:
        if looks_like_secret_value(value):
            return SerializeResult(value=REDACTED, redacted=True, approx_bytes=len(REDACTED))
        # Scrub secret substrings inside otherwise-benign strings.
        scrubbed = scrub_text(value)
        redacted = scrubbed != value
        text, trunc = _truncate_string(scrubbed, limits.max_string_length)
        return SerializeResult(
            value=text,
            truncated=trunc,
            redacted=redacted,
            approx_bytes=len(text),
        )

    if value_type is _EXACT_BYTES:
        preview = value[: limits.max_string_length]
        # Decode for display only — never eval.
        text = preview.decode("utf-8", errors="replace")
        if looks_like_secret_value(text):
            return SerializeResult(value=REDACTED, redacted=True, approx_bytes=len(REDACTED))
        trunc = len(value) > limits.max_string_length
        out = {"__bytes__": text, "__len__": len(value)}
        return SerializeResult(value=out, truncated=trunc, approx_bytes=len(text) + 32)

    if value_type is _EXACT_LIST or value_type is _EXACT_TUPLE:
        items: list[Any] = []
        truncated = False
        total = 0
        length = len(value)
        limit_n = min(length, limits.max_collection_items)
        if length > limits.max_collection_items:
            truncated = True
        for i in range(limit_n):
            child = safe_serialize(value[i], limits=limits, _depth=_depth + 1)
            items.append(child.value)
            total += child.approx_bytes
            truncated = truncated or child.truncated or child.redacted
            if total > limits.max_value_bytes:
                truncated = True
                items.append({"__truncated__": "max_value_bytes"})
                break
        if truncated and length > len(items):
            omitted = length - sum(1 for x in items if not (isinstance(x, dict) and "__truncated__" in x))
            items.append({"__truncated__": "collection", "__omitted__": max(omitted, 1)})
        wrapper: Any = items if value_type is _EXACT_LIST else {"__tuple__": items}
        return SerializeResult(value=wrapper, truncated=truncated, approx_bytes=total)

    if value_type is _EXACT_DICT:
        out_dict: dict[str, Any] = {}
        truncated = False
        total = 0
        # list(dict) on exact dict yields keys without calling user code.
        keys = list(value)
        length = len(keys)
        if length > limits.max_collection_items:
            keys = keys[: limits.max_collection_items]
            truncated = True
        for key in keys:
            if type(key) is str:
                key_str = key
            elif type(key) in _EXACT_SCALARS:
                key_str = str(key)
            else:
                key_str = f"<key:{type(key).__name__}>"
                truncated = True

            if is_secret_name(key_str):
                out_dict[key_str] = REDACTED
                truncated = True
                continue

            child = safe_serialize(value[key], name=key_str, limits=limits, _depth=_depth + 1)
            out_dict[key_str] = child.value
            total += child.approx_bytes
            truncated = truncated or child.truncated or child.redacted
            if total > limits.max_value_bytes:
                truncated = True
                out_dict["__truncated__"] = "max_value_bytes"
                break
        return SerializeResult(value=out_dict, truncated=truncated, approx_bytes=total)

    if value_type is _EXACT_SET or value_type is _EXACT_FROZENSET:
        # Convert via bounded iteration of the exact set — no user __iter__.
        as_list = []
        for i, item in enumerate(value):
            if i >= limits.max_collection_items:
                break
            as_list.append(item)
        result = safe_serialize(as_list, limits=limits, _depth=_depth)
        if len(value) > limits.max_collection_items:
            result.truncated = True
        return result

    # Refuse everything else — including subclasses of list/dict/set.
    return _refuse("unsafe_type", value)


def dumps_bounded(value: Any, limits: SnapshotLimits | None = None) -> tuple[str, bool]:
    """JSON-encode a safe_serialize result; truncate the JSON blob if needed."""
    limits = limits or SnapshotLimits()
    result = safe_serialize(value, limits=limits)
    try:
        raw = json.dumps(result.value, ensure_ascii=False, default=None)
    except (TypeError, ValueError):
        raw = json.dumps({"__error__": "json_encode_failed", **_type_tag(value)})
        return raw, True
    if len(raw.encode("utf-8")) > limits.max_value_bytes:
        return (
            json.dumps({"__truncated__": "max_value_bytes", "__type__": type(value).__name__}),
            True,
        )
    return raw, result.truncated or result.redacted or result.skipped
