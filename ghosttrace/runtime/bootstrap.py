"""Bootstrap runner — executes a target script under GhostTrace instrumentation.

The target always runs in THIS process when bootstrap is invoked as
``python -m ghosttrace.runtime.bootstrap ...``. The CLI spawns that as a
child process so instrumentation stays isolated from the CLI itself.
"""

from __future__ import annotations

import argparse
import os
import runpy
import sys
import traceback
from pathlib import Path

from ghosttrace.runtime.events import EventType, TraceEvent, new_session_id, reset_event_id_counter
from ghosttrace.runtime.snapshots import reset_snapshot_id_counter
from ghosttrace.runtime.tracer import RuntimeTracer
from ghosttrace.security.redaction import scrub_text
from ghosttrace.storage.event_writer import EventWriter
from ghosttrace.storage.sessions import SessionMeta, SessionStore
from ghosttrace.storage.snapshot_writer import SnapshotWriter


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ghosttrace-bootstrap")
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--session-dir", required=True)
    parser.add_argument("--project-root", default=None)
    parser.add_argument("script", help="Path to the Python script to run")
    parser.add_argument("script_args", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def run_target(
    script: str,
    script_args: list[str],
    *,
    session_id: str,
    session_dir: Path,
    project_root: str | None,
) -> int:
    """Instrument and execute *script*. Return the process exit code."""
    reset_event_id_counter(1)
    reset_snapshot_id_counter(1)
    store = SessionStore(session_dir.parent)
    writer = EventWriter(session_dir / "events.jsonl")
    snap_writer = SnapshotWriter(session_dir / "snapshots.jsonl")

    meta = SessionMeta(
        session_id=session_id,
        project_path=project_root or str(Path.cwd()),
        target=str(Path(script).resolve()),
        mode="flight-recorder",
        status="running",
        argv=[script, *script_args],
    )
    store.write_metadata(session_dir, meta)

    def sink(event: TraceEvent) -> None:
        writer.write(event)

    tracer = RuntimeTracer(
        session_id=session_id,
        project_root=project_root,
        extra_sink=sink,
        snapshot_sink=snap_writer.write,
    )

    writer.write(
        TraceEvent(
            session_id=session_id,
            event_type=EventType.SESSION_START,
            process_id=os.getpid(),
            payload={"target": meta.target},
        )
    )

    exit_code = 0
    uncaught: BaseException | None = None

    original_argv = sys.argv[:]
    sys.argv = [script, *[a for a in script_args if a != "--"]]

    tracer.start()
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as exc:
        code = exc.code
        if code is None:
            exit_code = 0
        elif isinstance(code, int):
            exit_code = code
        else:
            exit_code = 1
    except BaseException as exc:
        uncaught = exc
        exit_code = 1
        writer.write(
            TraceEvent(
                session_id=session_id,
                event_type=EventType.EXCEPTION,
                process_id=os.getpid(),
                function="<module>",
                file=str(Path(script).resolve()),
                line=None,
                payload={
                    "exception_type": type(exc).__name__,
                    "exception_message": scrub_text(str(exc)),
                    "uncaught": True,
                    "traceback": scrub_text(traceback.format_exc()),
                },
            )
        )
        traceback.print_exc()
    finally:
        tracer.stop()
        writer.write(
            TraceEvent(
                session_id=session_id,
                event_type=EventType.SESSION_END,
                process_id=os.getpid(),
                payload={
                    "exit_code": exit_code,
                    "uncaught": uncaught is not None,
                    "snapshots": snap_writer.count,
                    "recorder_dropped": tracer.recorder.dropped,
                    "recorder_bytes": tracer.recorder.total_bytes,
                },
            )
        )
        writer.close()
        snap_writer.close()
        meta.status = "failed" if exit_code != 0 else "ok"
        meta.exit_code = exit_code
        meta.snapshot_count = snap_writer.count
        meta.mark_ended()
        store.write_metadata(session_dir, meta)
        sys.argv = original_argv

    return exit_code


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    session_id = args.session_id or new_session_id()
    session_dir = Path(args.session_dir)
    session_dir.mkdir(parents=True, exist_ok=True)
    project_root = args.project_root or str(Path.cwd())
    script = args.script
    if not Path(script).is_file():
        print(f"ghosttrace: script not found: {script}", file=sys.stderr)
        return 2
    return run_target(
        script,
        args.script_args,
        session_id=session_id,
        session_dir=session_dir,
        project_root=project_root,
    )


if __name__ == "__main__":
    raise SystemExit(main())
