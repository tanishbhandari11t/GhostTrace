"""Bounded serialization safety tests."""

from __future__ import annotations

from ghosttrace.security.redaction import REDACTED
from ghosttrace.security.serialization import SnapshotLimits, safe_serialize


class Evil:
    @property
    def password(self):
        raise RuntimeError("property accessed")

    def __repr__(self):
        raise RuntimeError("repr called")

    def __str__(self):
        raise RuntimeError("str called")


def test_scalars():
    assert safe_serialize(42).value == 42
    assert safe_serialize(3.14).value == 3.14
    assert safe_serialize(True).value is True
    assert safe_serialize(None).value is None


def test_string_truncation():
    limits = SnapshotLimits(max_string_length=10)
    result = safe_serialize("abcdefghijklmnop", limits=limits)
    assert result.truncated is True
    assert result.value.startswith("abcdefghij")


def test_collection_limit():
    limits = SnapshotLimits(max_collection_items=3)
    result = safe_serialize(list(range(100)), limits=limits)
    assert result.truncated is True
    assert isinstance(result.value, list)
    assert len(result.value) <= 5


def test_secret_name_redacted():
    result = safe_serialize("super-secret", name="api_key")
    assert result.redacted is True
    assert result.value == REDACTED


def test_dict_secret_key_redacted():
    result = safe_serialize({"password": "hunter2", "user_id": 42})
    assert result.value["password"] == REDACTED
    assert result.value["user_id"] == 42


def test_unsafe_object_not_reprd():
    result = safe_serialize(Evil())
    assert result.skipped is True
    assert result.value["__skipped__"] == "unsafe_type"
    assert "Evil" in result.value["__type__"]


def test_max_depth():
    nested = {"a": {"b": {"c": {"d": 1}}}}
    limits = SnapshotLimits(max_depth=2)
    result = safe_serialize(nested, limits=limits)
    assert result.truncated is True


def test_large_list_bounded():
    limits = SnapshotLimits(max_collection_items=5, max_value_bytes=200)
    result = safe_serialize(list(range(10_000)), limits=limits)
    assert result.truncated is True


def test_exact_dict_ok_subclass_not():
    assert safe_serialize({"a": 1}).skipped is False

    class Sub(dict):
        pass

    assert safe_serialize(Sub(a=1)).skipped is True
