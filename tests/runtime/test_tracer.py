"""Integration-style tests for RuntimeTracer against real Python functions."""

from __future__ import annotations

from pathlib import Path

from ghosttrace.runtime.events import EventType, reset_event_id_counter
from ghosttrace.runtime.recorder import FlightRecorder
from ghosttrace.runtime.tracer import RuntimeTracer


def setup_function():
    reset_event_id_counter(1)


def _run_under_tracer(project_root: str, fn):
    recorder = FlightRecorder()
    tracer = RuntimeTracer(session_id="gt_test", project_root=project_root, recorder=recorder)
    tracer.start()
    try:
        return fn(), recorder.snapshot()
    finally:
        tracer.stop()


def test_call_and_return_events(tmp_path):
    # Write a tiny module under tmp_path so project_root filtering includes it.
    mod = tmp_path / "sample_add.py"
    mod.write_text(
        "def add(a, b):\n"
        "    return a + b\n",
        encoding="utf-8",
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("sample_add", mod)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result, events = _run_under_tracer(str(tmp_path), lambda: module.add(2, 3))
    assert result == 5

    calls = [e for e in events if e.event_type == EventType.FUNCTION_CALL]
    returns = [e for e in events if e.event_type == EventType.FUNCTION_RETURN]
    assert any(e.function == "add" for e in calls)
    assert any(e.function == "add" for e in returns)
    add_call = next(e for e in calls if e.function == "add")
    add_ret = next(e for e in returns if e.function == "add")
    assert add_ret.parent_event_id == add_call.event_id
    assert add_ret.payload.get("return_type") == "int"


def test_nested_parent_ids(tmp_path):
    mod = tmp_path / "nested.py"
    mod.write_text(
        "def inner():\n"
        "    return 1\n"
        "def outer():\n"
        "    return inner()\n",
        encoding="utf-8",
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("nested", mod)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result, events = _run_under_tracer(str(tmp_path), module.outer)
    assert result == 1
    calls = {e.function: e for e in events if e.event_type == EventType.FUNCTION_CALL}
    assert calls["inner"].parent_event_id == calls["outer"].event_id


def test_recursive_factorial(tmp_path):
    mod = tmp_path / "fact.py"
    mod.write_text(
        "def factorial(n):\n"
        "    if n <= 1:\n"
        "        return 1\n"
        "    return n * factorial(n - 1)\n",
        encoding="utf-8",
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("fact", mod)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result, events = _run_under_tracer(str(tmp_path), lambda: module.factorial(5))
    assert result == 120
    calls = [e for e in events if e.event_type == EventType.FUNCTION_CALL and e.function == "factorial"]
    assert len(calls) == 5


def test_caught_exception_does_not_abort(tmp_path):
    mod = tmp_path / "caught.py"
    mod.write_text(
        "def boom():\n"
        "    try:\n"
        "        return 10 / 0\n"
        "    except ZeroDivisionError:\n"
        "        return 'recovered'\n",
        encoding="utf-8",
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("caught", mod)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result, events = _run_under_tracer(str(tmp_path), module.boom)
    assert result == "recovered"
    exceptions = [e for e in events if e.event_type == EventType.EXCEPTION]
    assert any(e.payload.get("exception_type") == "ZeroDivisionError" for e in exceptions)


def test_uncaught_exception_recorded(tmp_path):
    mod = tmp_path / "uncaught.py"
    mod.write_text(
        "def divide(a, b):\n"
        "    return a / b\n",
        encoding="utf-8",
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("uncaught", mod)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    recorder = FlightRecorder()
    tracer = RuntimeTracer(session_id="gt_test", project_root=str(tmp_path), recorder=recorder)
    tracer.start()
    raised = None
    try:
        try:
            module.divide(10, 0)
        except ZeroDivisionError as exc:
            raised = exc
    finally:
        tracer.stop()

    assert raised is not None
    events = recorder.snapshot()
    assert any(
        e.event_type == EventType.EXCEPTION
        and e.payload.get("exception_type") == "ZeroDivisionError"
        for e in events
    )


def test_target_stdout_unchanged(tmp_path, capsys):
    mod = tmp_path / "printy.py"
    mod.write_text(
        "def speak():\n"
        "    print('hello-ghosttrace')\n"
        "    return 1\n",
        encoding="utf-8",
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("printy", mod)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    _run_under_tracer(str(tmp_path), module.speak)
    captured = capsys.readouterr()
    assert "hello-ghosttrace" in captured.out
