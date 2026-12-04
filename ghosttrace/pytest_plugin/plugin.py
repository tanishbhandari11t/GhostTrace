"""GhostTrace pytest plugin — per-test flight recording on failure."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from ghosttrace.engine.report import ReportBuilder
from ghosttrace.runtime.events import (
    EventType,
    TraceEvent,
    new_session_id,
    reset_event_id_counter,
)
from ghosttrace.runtime.snapshots import reset_snapshot_id_counter
from ghosttrace.runtime.tracer import RuntimeTracer
from ghosttrace.security.redaction import scrub_text
from ghosttrace.storage.event_writer import EventWriter
from ghosttrace.storage.sessions import SessionMeta, SessionStore
from ghosttrace.storage.snapshot_writer import SnapshotWriter

_STASH_KEY = pytest.StashKey["GhostTraceTestState"]()


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("ghosttrace")
    group.addoption(
        "--ghosttrace",
        action="store_true",
        default=False,
        help="Record runtime evidence for tests (sessions under .ghosttrace/).",
    )
    group.addoption(
        "--ghosttrace-keep-passed",
        action="store_true",
        default=False,
        help="Also keep sessions for passing tests (default: failures only).",
    )
    group.addoption(
        "--ghosttrace-project-root",
        action="store",
        default=None,
        help="Limit tracing to this directory (default: pytest rootpath).",
    )


def pytest_configure(config: pytest.Config) -> None:
    if not config.getoption("--ghosttrace"):
        return
    plugin = GhostTracePlugin(config)
    config.pluginmanager.register(plugin, "ghosttrace-recorder")
    config._ghosttrace_plugin = plugin  # type: ignore[attr-defined]


@dataclass
class GhostTraceTestState:
    session_id: str
    session_dir: Path
    writer: EventWriter
    snap_writer: SnapshotWriter
    tracer: RuntimeTracer
    meta: SessionMeta
    store: SessionStore
    failed: bool = False
    skipped: bool = False
    longrepr: str = ""
    reports: list[Any] = field(default_factory=list)


class GhostTracePlugin:
    """Per-test instrumentation. One session directory per test item."""

    def __init__(self, config: pytest.Config) -> None:
        self.config = config
        self.keep_passed = bool(config.getoption("--ghosttrace-keep-passed"))
        root_opt = config.getoption("--ghosttrace-project-root")
        self.project_root = str(Path(root_opt).resolve()) if root_opt else str(config.rootpath)
        self.store = SessionStore(Path(config.rootpath) / ".ghosttrace" / "sessions")
        self.failed_sessions: list[tuple[str, str]] = []  # (nodeid, session_id)
        self.enabled_count = 0

    def pytest_runtest_setup(self, item: pytest.Item) -> None:
        reset_event_id_counter(1)
        reset_snapshot_id_counter(1)

        session_id = new_session_id()
        session_dir = self.store.root / session_id
        session_dir.mkdir(parents=True, exist_ok=True)

        writer = EventWriter(session_dir / "events.jsonl")
        snap_writer = SnapshotWriter(session_dir / "snapshots.jsonl")
        meta = SessionMeta(
            session_id=session_id,
            project_path=self.project_root,
            target=item.nodeid,
            mode="pytest",
            status="running",
            argv=[item.nodeid],
            test_nodeid=item.nodeid,
            source="pytest",
        )
        self.store.write_metadata(session_dir, meta)

        def sink(event: TraceEvent) -> None:
            writer.write(event)

        tracer = RuntimeTracer(
            session_id=session_id,
            project_root=self.project_root,
            extra_sink=sink,
            snapshot_sink=snap_writer.write,
        )

        writer.write(
            TraceEvent(
                session_id=session_id,
                event_type=EventType.SESSION_START,
                process_id=os.getpid(),
                payload={"target": item.nodeid, "source": "pytest"},
            )
        )
        writer.write(
            TraceEvent(
                session_id=session_id,
                event_type=EventType.TEST_START,
                process_id=os.getpid(),
                function=item.name,
                payload={"nodeid": item.nodeid},
            )
        )

        tracer.start()
        self.enabled_count += 1
        item.stash[_STASH_KEY] = GhostTraceTestState(
            session_id=session_id,
            session_dir=session_dir,
            writer=writer,
            snap_writer=snap_writer,
            tracer=tracer,
            meta=meta,
            store=self.store,
        )

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item: pytest.Item, call: pytest.CallInfo):
        outcome = yield
        report = outcome.get_result()
        state = item.stash.get(_STASH_KEY, None)
        if state is None:
            return
        state.reports.append(report)
        if report.when == "call":
            # Stop tracing immediately after the call phase so pytest's own
            # assertion introspection / reporting is not instrumented.
            try:
                state.tracer.stop()
            except Exception:
                pass
            if report.failed:
                state.failed = True
                state.longrepr = scrub_text(str(report.longrepr))
        if report.skipped:
            state.skipped = True

    def pytest_runtest_teardown(self, item: pytest.Item, nextitem: pytest.Item | None) -> None:
        state = item.stash.get(_STASH_KEY, None)
        if state is None:
            return

        try:
            state.tracer.stop()
        except Exception:
            pass

        failed = state.failed
        event_type = EventType.TEST_FAIL if failed else EventType.TEST_PASS
        state.writer.write(
            TraceEvent(
                session_id=state.session_id,
                event_type=event_type,
                process_id=os.getpid(),
                function=item.name,
                payload={
                    "nodeid": item.nodeid,
                    "failed": failed,
                    "longrepr": state.longrepr if failed else "",
                },
            )
        )

        if failed and state.longrepr:
            # Synthetic exception evidence for the investigation engine.
            state.writer.write(
                TraceEvent(
                    session_id=state.session_id,
                    event_type=EventType.EXCEPTION,
                    process_id=os.getpid(),
                    function=item.name,
                    file=str(getattr(item, "path", "") or ""),
                    line=None,
                    payload={
                        "exception_type": "AssertionError"
                        if "AssertionError" in state.longrepr
                        else "Exception",
                        "exception_message": state.longrepr.splitlines()[-1][:500]
                        if state.longrepr
                        else "test failed",
                        "uncaught": True,
                        "pytest_nodeid": item.nodeid,
                    },
                )
            )

        exit_code = 1 if failed else 0
        state.writer.write(
            TraceEvent(
                session_id=state.session_id,
                event_type=EventType.SESSION_END,
                process_id=os.getpid(),
                payload={
                    "exit_code": exit_code,
                    "failed": failed,
                    "snapshots": state.snap_writer.count,
                },
            )
        )
        state.writer.close()
        state.snap_writer.close()

        state.meta.status = "failed" if failed else "ok"
        state.meta.exit_code = exit_code
        state.meta.snapshot_count = state.snap_writer.count
        state.meta.mark_ended()
        state.store.write_metadata(state.session_dir, state.meta)

        keep = failed or self.keep_passed
        if keep:
            if failed:
                self.failed_sessions.append((item.nodeid, state.session_id))
        else:
            shutil.rmtree(state.session_dir, ignore_errors=True)

        # Drop stash reference
        if _STASH_KEY in item.stash:
            del item.stash[_STASH_KEY]

    def pytest_terminal_summary(self, terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None:
        if not self.enabled_count:
            return
        tr = terminalreporter
        tr.write_sep("=", "GhostTrace")
        if not self.failed_sessions and not self.keep_passed:
            tr.write_line("No failed tests captured (passing sessions discarded).")
            tr.write_line(f"Sessions dir: {self.store.root}")
            return

        for nodeid, session_id in self.failed_sessions:
            session_dir = self.store.root / session_id
            try:
                meta = self.store.read_metadata(session_id)
                events = self.store.load_events(session_id)
                snapshots = self.store.load_snapshots(session_id)
                report = ReportBuilder().build(
                    meta=meta,
                    events=events,
                    snapshots=snapshots,
                    session_dir=session_dir,
                )
            except Exception as exc:
                tr.write_line(f"  {nodeid}: session {session_id} (report error: {exc})")
                continue

            tr.write_line(f"FAILED {nodeid}")
            tr.write_line(f"  Session: {session_id}")
            tr.write_line(f"  Kind:    {report.failure.kind.value}")
            if report.failure.exception_type:
                tr.write_line(
                    f"  Error:   {report.failure.exception_type}: {report.failure.message}"
                )
            if report.call_chain:
                tr.write_line("  Trace:   " + " -> ".join(f"{n}()" for n in report.call_chain))
            if report.suspicious:
                s = report.suspicious[0]
                tr.write_line(f"  Suspect: {s.name}={s.value!r} (heuristic)")
            tr.write_line(f"  Saved:   {session_dir}")
            tr.write_line(f"  Inspect: ghosttrace report {session_id}")

        tr.write_line(f"Sessions dir: {self.store.root}")
