"""SnapshotEngine tests."""

from __future__ import annotations

from ghosttrace.runtime.snapshots import SnapshotEngine, reset_snapshot_id_counter
from ghosttrace.security.redaction import REDACTED
from ghosttrace.security.serialization import SnapshotLimits


def setup_function():
    reset_snapshot_id_counter(1)


def test_capture_locals_scalars():
    engine = SnapshotEngine()

    def target():
        subtotal = 1200
        discount = 1800
        total = -600
        return engine.capture_locals(__import__("sys")._getframe())

    snap = target()
    names = {v.name: v for v in snap.variables}
    assert names["subtotal"].value == 1200
    assert names["discount"].value == 1800
    assert names["total"].value == -600


def test_capture_redacts_secrets():
    engine = SnapshotEngine()

    def target():
        password = "my-super-secret"
        api_key = "secret-token"
        user_id = 42
        return engine.capture_locals(__import__("sys")._getframe())

    snap = target()
    by_name = {v.name: v for v in snap.variables}
    assert by_name["password"].value == REDACTED
    assert by_name["password"].redacted is True
    assert by_name["api_key"].value == REDACTED
    assert by_name["user_id"].value == 42


def test_large_object_bounded():
    engine = SnapshotEngine(limits=SnapshotLimits(max_collection_items=10, max_snapshot_bytes=2048))

    def target():
        data = list(range(10_000))
        return engine.capture_locals(__import__("sys")._getframe())

    snap = target()
    data_var = next(v for v in snap.variables if v.name == "data")
    assert data_var.truncated is True or snap.truncated is True
    # Must not materialize 10k ints unboundedly in the serialized form.
    if isinstance(data_var.value, list):
        assert len(data_var.value) < 50
