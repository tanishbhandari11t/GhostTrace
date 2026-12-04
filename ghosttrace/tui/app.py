"""GhostTrace cockpit TUI — Textual UI matching the product mockup."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Footer, Label, ListItem, ListView, RichLog, Static

from ghosttrace.tui.data import CockpitData, CockpitState


class GhostTraceApp(App[None]):
    """Premium cyberpunk debugging cockpit."""

    CSS_PATH = "styles.tcss"
    TITLE = "GhostTrace"
    BINDINGS = [
        Binding("ctrl+r", "rerun", "Re-run", show=True),
        Binding("ctrl+d", "diff", "Trace Diff", show=True),
        Binding("ctrl+e", "open_editor", "Open Editor", show=True),
        Binding("ctrl+i", "insight", "Insights", show=True),
        Binding("f5", "refresh", "Refresh", show=True),
        Binding("q", "quit", "Quit", show=True),
    ]

    def __init__(self, cwd: Path | None = None) -> None:
        super().__init__()
        self.data = CockpitData(cwd)
        self._state: CockpitState | None = None

    def compose(self) -> ComposeResult:
        # Header
        with Horizontal(id="header"):
            yield Label("👻 GhostTrace  [dim]See what really happened.[/dim]", id="header-brand")
            yield Label("", id="header-meta")
            yield Label("● Local Mode | No API Key Required", id="header-local")

        # Fail banner
        with Horizontal(id="fail-banner"):
            yield Label("No session loaded", id="fail-text")
            with Horizontal(id="fail-actions"):
                yield Button("Re-run", id="btn-rerun", variant="primary")
                yield Button("Compare", id="btn-compare", variant="primary")
                yield Button("Export", id="btn-export", variant="primary")

        # Body
        with Horizontal(id="body"):
            with Vertical(id="sidebar"):
                yield Static("  ◆ Debug Session", classes="nav-item active")
                yield Static("  ○ Trace Explorer", classes="nav-item")
                yield Static("  ○ Compare Runs", classes="nav-item")
                yield Static("  ○ Performance", classes="nav-item")
                yield Static("  ○ Settings", classes="nav-item")
                yield Static("  ○ About", classes="nav-item")
                yield Static("LAST RUNS", classes="sidebar-title")
                yield ListView(id="session-list")
                yield Static(
                    "[bold cyan]Try Trace Diff[/bold cyan]\n"
                    "Compare pass vs fail and\n"
                    "find where runs diverged.\n"
                    "[dim]Ctrl+D[/dim]",
                    id="promo",
                )

            with Vertical(id="main-col"):
                with Horizontal(id="mid"):
                    with Vertical(id="code-panel"):
                        yield Static("", id="code-tabs")
                        yield RichLog(id="code-view", highlight=False, markup=True, wrap=False)
                        yield Static("", id="error-box")

                    with Vertical(id="right-panel"):
                        with Vertical(id="trace-panel"):
                            yield Static(" TRACE EXPLORER", classes="panel-title")
                            yield RichLog(id="trace-tree", markup=True, wrap=False)
                        with Vertical(id="vars-panel"):
                            yield Static(" VARIABLES @ ERROR", classes="panel-title")
                            yield RichLog(id="vars-table", markup=True, wrap=False)

                yield Static("", id="timeline")

                with Horizontal(id="bottom"):
                    with Vertical(id="diff-panel"):
                        yield Static(" TRACE DIFF (Pass vs Fail)", classes="panel-title")
                        yield RichLog(id="diff-body", markup=True, wrap=True)
                    with Vertical(id="insights-panel"):
                        yield Static(" INSIGHTS", classes="panel-title")
                        yield RichLog(id="insights-body", markup=True, wrap=True)
                    with Vertical(id="actions-panel"):
                        yield Static(" QUICK ACTIONS", classes="panel-title")
                        with Vertical(id="actions-grid"):
                            yield Button("View Call Graph", id="act-graph")
                            yield Button("Open in Editor", id="act-editor")
                            yield Button("Explain Error", id="act-explain")
                            yield Button("Compare Prev", id="act-compare")
                            yield Button("Generate Report", id="act-report")
                            yield Button("Refresh", id="act-refresh")

        with Horizontal(id="footer-bar"):
            yield Label(
                "Ctrl+R Re-run  │  Ctrl+D Trace Diff  │  Ctrl+E Editor  │  F5 Refresh  │  Q Quit"
            )
            yield Label("● Ready", id="footer-ready")

    def on_mount(self) -> None:
        self.query_one("#header-meta", Label).update(
            f"Python {self.data.state.python_version}   Project: {self.data.state.project_name}"
        )
        self.action_refresh()

    def action_refresh(self) -> None:
        self.data.refresh_sessions()
        self._rebuild_session_list()
        state = self.data.load_latest()
        self._state = state
        self._render_all()
        self.query_one("#footer-ready", Label).update("● Ready")

    def action_rerun(self) -> None:
        self._rerun_active()

    def action_diff(self) -> None:
        self._focus_diff()

    def action_open_editor(self) -> None:
        self._open_in_editor()

    def action_insight(self) -> None:
        body = self.query_one("#insights-body", RichLog)
        body.clear()
        body.write(self.data.heuristic_insight())

    def _rebuild_session_list(self) -> None:
        lv = self.query_one("#session-list", ListView)
        lv.clear()
        for s in self.data.state.sessions[:12]:
            mark = "✗" if s.status != "ok" else "✓"
            color = "red" if s.status != "ok" else "green"
            name = Path(s.target).name if s.target else s.session_id
            if s.test_nodeid:
                name = s.test_nodeid.split("::")[-1]
            label = Text.from_markup(f"[{color}]{mark}[/{color}] {name}")
            item = ListItem(Label(label), id=f"sess-{s.session_id}")
            setattr(item, "session_id", s.session_id)
            lv.append(item)

    def _render_all(self) -> None:
        state = self._state
        banner = self.query_one("#fail-banner")
        fail_text = self.query_one("#fail-text", Label)

        if state is None or state.active is None or state.report is None:
            banner.add_class("ok")
            fail_text.update("No GhostTrace sessions — run a script or pytest --ghosttrace")
            self.query_one("#code-view", RichLog).clear()
            self.query_one("#code-view", RichLog).write(
                "[dim]Waiting for evidence…[/dim]\n\n"
                "  ghosttrace run app.py\n"
                "  pytest --ghosttrace\n"
                "  then press F5"
            )
            return

        report = state.report
        fail = report.get("failure") or {}
        if state.failed:
            banner.remove_class("ok")
            target = Path(state.active.target).name if state.active.target else state.active.session_id
            if state.active.test_nodeid:
                target = state.active.test_nodeid.split("::")[-1]
            msg = fail.get("message") or ""
            et = fail.get("exception_type") or "Failure"
            fail_text.update(f"Test Failed: {target}   {et}: {msg}")
        else:
            banner.add_class("ok")
            fail_text.update(f"Session OK: {state.active.session_id}  exit={state.active.exit_code}")

        self._render_code(state)
        self._render_trace(state)
        self._render_vars(state)
        self._render_timeline(state)
        self._render_diff(state)
        self._render_insights(state)

    def _render_code(self, state: CockpitState) -> None:
        tabs = self.query_one("#code-tabs", Static)
        src_name = Path(state.source_path).name if state.source_path else "—"
        tabs.update(f" {src_name} ")

        log = self.query_one("#code-view", RichLog)
        log.clear()
        fail_line = (state.report or {}).get("failure", {}).get("line")
        lines = state.source_lines
        if not lines:
            log.write("[dim]Source file not found on disk.[/dim]")
        else:
            # Show a window around the failure line
            focus = int(fail_line) if fail_line else max(1, len(lines) // 2)
            start = max(1, focus - 12)
            end = min(len(lines), focus + 12)
            for lineno in range(start, end + 1):
                text = lines[lineno - 1]
                inline = state.inline_values.get(lineno, [])
                gutter = f"{lineno:4d}"
                if fail_line and lineno == int(fail_line):
                    row = Text.from_markup(
                        f"[bold red]❯{gutter}[/bold red] [white on #7f1d1d]{text}[/]"
                    )
                else:
                    row = Text(f" {gutter} ") + Text(text)
                if inline:
                    row = row + Text.from_markup(
                        "  [purple]" + "  ".join(inline[:2]) + "[/purple]"
                    )
                log.write(row)

        err = self.query_one("#error-box", Static)
        if fail_line and state.failed:
            sus = (state.report or {}).get("suspicious") or []
            detail = sus[0]["reason"] if sus else (state.report or {}).get("failure", {}).get("message", "")
            err.update(
                f"[bold red]Error Here[/bold red]  line {fail_line}\n{detail}"
            )
        else:
            err.update("")

    def _render_trace(self, state: CockpitState) -> None:
        log = self.query_one("#trace-tree", RichLog)
        log.clear()
        report = state.report or {}
        tree = report.get("call_tree_text") or ""
        chain = report.get("call_chain") or []
        fail = report.get("failure") or {}
        if tree:
            for line in tree.splitlines():
                if fail.get("function") and fail["function"] in line:
                    log.write(Text.from_markup(f"[red]✗ {line}[/red]  [bold]Divergence[/bold]"))
                else:
                    log.write(line)
        elif chain:
            for i, name in enumerate(chain):
                pad = "  " * i
                log.write(f"{pad}→ {name}()")
        else:
            log.write("[dim]No call tree[/dim]")

    def _render_vars(self, state: CockpitState) -> None:
        log = self.query_one("#vars-table", RichLog)
        log.clear()
        vars_ = (state.report or {}).get("variables") or []
        seen: set[str] = set()
        for var in reversed(vars_):
            name = str(var.get("name") or "")
            if not name or name.startswith("@") or name in seen:
                continue
            if var.get("skipped"):
                continue
            seen.add(name)
            val = var.get("value")
            val_s = repr(val)
            if len(val_s) > 42:
                val_s = val_s[:39] + "..."
            if var.get("redacted"):
                log.write(Text.from_markup(f"[yellow]{name:16}[/yellow] ********"))
            elif name in {"total", "new_balance", "discount"} and isinstance(val, (int, float)) and val < 0:
                log.write(Text.from_markup(f"[red]⚠ {name:14}[/red] {val_s}"))
            else:
                log.write(Text.from_markup(f"[cyan]{name:16}[/cyan] {val_s}"))
            if len(seen) >= 16:
                break
        if not seen:
            log.write("[dim]No captured locals[/dim]")

    def _render_timeline(self, state: CockpitState) -> None:
        tl = self.query_one("#timeline", Static)
        recent = (state.report or {}).get("recent_events") or []
        parts: list[str] = ["[cyan]Start[/cyan]"]
        for ev in recent:
            et = ev.get("type")
            fn = ev.get("function") or ""
            if et == "exception":
                parts.append(f"[red]⚠ {fn or 'Crash'}[/red]")
            elif et == "function_call" and fn not in {"<genexpr>", "<module>"}:
                parts.append(f"[white]{fn}[/white]")
        if state.failed:
            parts.append("[red bold]Crash[/red bold]")
        else:
            parts.append("[green]End[/green]")
        tl.update("  Execution  " + " ─→ ".join(parts[:10]))

    def _render_diff(self, state: CockpitState) -> None:
        log = self.query_one("#diff-body", RichLog)
        log.clear()
        diff = state.diff
        if not diff:
            log.write("[dim]No second session to compare.\nRun a passing and failing capture.[/dim]")
            return
        log.write(
            f"A [green]{diff.get('session_a')}[/green] ({diff.get('status_a')})  vs  "
            f"B [red]{diff.get('session_b')}[/red] ({diff.get('status_b')})"
        )
        log.write(
            f"Matched {diff.get('matched_functions')}  ·  "
            f"Δ values {diff.get('changed_values')}  ·  "
            f"ratio {diff.get('match_ratio')}"
        )
        first = diff.get("first_divergence")
        if first:
            log.write(Text.from_markup(f"[bold yellow]First Difference:[/bold yellow] {first.get('detail')}"))
            if first.get("line"):
                log.write(f"Line {first.get('line')}  ·  {first.get('kind')}")
            for vd in (first.get("values") or [])[:4]:
                log.write(
                    f"  {vd.get('name')}: [green]{vd.get('value_a')!r}[/green] → "
                    f"[red]{vd.get('value_b')!r}[/red]"
                )
        else:
            log.write(diff.get("reason", ""))

    def _render_insights(self, state: CockpitState) -> None:
        log = self.query_one("#insights-body", RichLog)
        log.clear()
        log.write("💡 " + self.data.heuristic_insight())
        notes = (state.report or {}).get("notes") or []
        for n in notes[:3]:
            log.write(f"[dim]• {n}[/dim]")

    def _focus_diff(self) -> None:
        self.query_one("#diff-body", RichLog).focus()
        self.notify("Trace Diff panel focused", severity="information")

    def _open_in_editor(self) -> None:
        state = self._state
        if not state or not state.source_path:
            self.notify("No source path", severity="warning")
            return
        path = state.source_path
        line = (state.report or {}).get("failure", {}).get("line") or 1
        # Best-effort: VS Code / Cursor CLI
        for cmd in (
            ["cursor", "-g", f"{path}:{line}"],
            ["code", "-g", f"{path}:{line}"],
        ):
            try:
                subprocess.Popen(cmd, shell=False)
                self.notify(f"Opened {Path(path).name}:{line}")
                return
            except OSError:
                continue
        self.notify(f"Open manually: {path}:{line}", severity="warning")

    def _rerun_active(self) -> None:
        state = self._state
        if not state or not state.active:
            self.notify("Nothing to re-run", severity="warning")
            return
        target = state.active.target
        self.notify(f"Re-run via CLI: ghosttrace run {target}", severity="information")

    def _export_report(self) -> None:
        state = self._state
        if not state or not state.active:
            return
        out = Path.cwd() / f"ghosttrace-report-{state.active.session_id}.json"
        import json

        out.write_text(json.dumps(state.report, indent=2), encoding="utf-8")
        self.notify(f"Wrote {out.name}")

    @on(ListView.Selected, "#session-list")
    def _session_selected(self, event: ListView.Selected) -> None:
        item = event.item
        sid = getattr(item, "session_id", None) if item is not None else None
        if not sid:
            return
        try:
            self._state = self.data.load_session(str(sid))
            self._render_all()
        except Exception as exc:
            self.notify(f"Load failed: {exc}", severity="error")

    @on(Button.Pressed, "#btn-rerun")
    def _btn_rerun(self) -> None:
        self._rerun_active()

    @on(Button.Pressed, "#act-refresh")
    def _btn_refresh(self) -> None:
        self.action_refresh()

    @on(Button.Pressed, "#btn-compare, #act-compare")
    def _btn_compare(self) -> None:
        self.action_diff()

    @on(Button.Pressed, "#btn-export, #act-report")
    def _btn_export(self) -> None:
        self._export_report()

    @on(Button.Pressed, "#act-editor")
    def _btn_editor(self) -> None:
        self._open_in_editor()

    @on(Button.Pressed, "#act-explain, #act-graph")
    def _btn_explain(self) -> None:
        self.action_insight()


def run_tui(cwd: Path | None = None) -> None:
    GhostTraceApp(cwd=cwd).run()


if __name__ == "__main__":
    run_tui()
