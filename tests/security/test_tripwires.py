"""Security tripwires — user code must never run during serialization."""

from __future__ import annotations

import os

import pytest

from ghosttrace.runtime.snapshots import SnapshotEngine
from ghosttrace.security.redaction import REDACTED
from ghosttrace.security.serialization import SnapshotLimits, safe_serialize


class Tripwire:
    """Any instance operation beyond type() must fail the test."""

    def __getattribute__(self, name: str):
        # Allow type() to work via object.__getattribute__ only for class lookup.
        # Block everything that would touch the instance.
        raise AssertionError(f"user __getattribute__ invoked for {name!r}")

    def __getattr__(self, name: str):
        raise AssertionError(f"user __getattr__ invoked for {name!r}")

    def __repr__(self) -> str:
        raise AssertionError("user __repr__ invoked")

    def __str__(self) -> str:
        raise AssertionError("user __str__ invoked")

    def __iter__(self):
        raise AssertionError("user __iter__ invoked")


class EvilList(list):
    def __iter__(self):
        raise AssertionError("EvilList.__iter__ invoked")

    def __getitem__(self, index):
        raise AssertionError("EvilList.__getitem__ invoked")


class EvilDict(dict):
    def __iter__(self):
        raise AssertionError("EvilDict.__iter__ invoked")

    def keys(self):
        raise AssertionError("EvilDict.keys invoked")

    def __getitem__(self, key):
        raise AssertionError("EvilDict.__getitem__ invoked")


class EvilSet(set):
    def __iter__(self):
        raise AssertionError("EvilSet.__iter__ invoked")


def test_tripwire_object_never_touched():
    result = safe_serialize(Tripwire())
    assert result.skipped is True
    assert result.reason == "unsafe_type"


def test_list_subclass_refused():
    result = safe_serialize(EvilList([1, 2, 3]))
    assert result.skipped is True
    assert result.reason == "unsafe_type"


def test_dict_subclass_refused():
    result = safe_serialize(EvilDict(a=1))
    assert result.skipped is True


def test_set_subclass_refused():
    result = safe_serialize(EvilSet([1, 2]))
    assert result.skipped is True


def test_os_environ_blocked_by_identity():
    result = safe_serialize(os.environ, name="config")
    assert result.redacted is True
    assert result.value == REDACTED
    assert result.reason == "environ_blocked"


def test_secret_value_patterns_redacted():
    samples = [
        "AKIAIOSFODNN7EXAMPLE",
        "sk_live_51Hxxxxxxxxxxxxxxxx",
        "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "Bearer eyJhbGciOiJIUzI1NiJ9.aaaa.bbbb",
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0In0.signaturepart",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIE",
    ]
    for sample in samples:
        result = safe_serialize(sample, name="payload")
        assert result.redacted is True, sample
        assert result.value == REDACTED, sample
        assert "AKIA" not in str(result.value)
        assert "sk_live" not in str(result.value)


def test_benign_string_not_redacted():
    result = safe_serialize("checkout total is fine", name="message")
    assert result.redacted is False
    assert "checkout" in result.value


def test_snapshot_engine_tripwire_local():
    engine = SnapshotEngine()

    def target():
        bomb = Tripwire()
        password = "hunter2"
        ok = 42
        return engine.capture_locals(__import__("sys")._getframe())

    snap = target()
    by_name = {v.name: v for v in snap.variables}
    assert by_name["bomb"].skipped is True
    assert by_name["password"].value == REDACTED
    assert by_name["ok"].value == 42


def test_large_object_memory_bound():
    engine = SnapshotEngine(
        limits=SnapshotLimits(
            max_collection_items=8,
            max_value_bytes=512,
            max_snapshot_bytes=1024,
        )
    )

    def target():
        data = list(range(1_000_000))
        return engine.capture_locals(__import__("sys")._getframe())

    snap = target()
    data_var = next(v for v in snap.variables if v.name == "data")
    assert data_var.truncated or data_var.skipped or snap.truncated
    # Serialized form must stay tiny relative to the million-int source.
    assert data_var.approx_bytes < 10_000
