"""Tests for instrumentation filters."""

from __future__ import annotations

from pathlib import Path

from ghosttrace.runtime import filters


def test_ghosttrace_package_frames_are_filtered():
    package_file = str(Path(filters.__file__).resolve())
    assert filters.is_ghosttrace_frame(package_file) is True


def test_synthetic_frames_filtered():
    assert filters.is_ghosttrace_frame("<string>") is True
    assert filters.is_ghosttrace_frame("<stdin>") is True


def test_user_file_not_filtered(tmp_path):
    user = tmp_path / "app.py"
    user.write_text("x = 1\n", encoding="utf-8")
    assert filters.is_ghosttrace_frame(str(user)) is False
    assert filters.should_trace_file(str(user), str(tmp_path)) is True


def test_project_root_excludes_outside(tmp_path):
    inside = tmp_path / "inside.py"
    inside.write_text("pass\n", encoding="utf-8")
    outside = tmp_path.parent / "outside_ghosttrace_test.py"
    outside.write_text("pass\n", encoding="utf-8")
    try:
        assert filters.should_trace_file(str(inside), str(tmp_path)) is True
        assert filters.should_trace_file(str(outside), str(tmp_path)) is False
    finally:
        if outside.exists():
            outside.unlink()
