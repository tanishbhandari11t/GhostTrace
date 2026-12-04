# GhostTrace

**Don't guess what your code did. See the evidence.**

Local-first runtime intelligence for Python developers and AI coding agents.

Record what your program actually did, inspect captured values, compare passing vs failing runs, and expose that evidence to your IDE and MCP-compatible agents — with no API key and no cloud required.

```powershell
pip install -e ".[dev,mcp]"
ghosttrace run examples/broken_checkout/checkout.py
ghosttrace ui
```

## Features

- **Flight recorder** — bounded runtime event capture (`sys.settrace`)
- **Safe snapshots** — redacted locals, exact-type serialization only
- **Investigation CLI** — `run`, `inspect`, `report`, `sessions`, `compare`, `clean`
- **Trace diff** — first meaningful divergence between two sessions
- **pytest plugin** — `pytest --ghosttrace` keeps failure sessions automatically
- **Cockpit TUI** — cyberpunk debugging UI (`ghosttrace ui`)
- **VS Code / Cursor extension** — inline values + session views
- **MCP server** — read-only tools for coding agents (`ghosttrace mcp`)

## Quick start

```powershell
# Activate your venv, then:
pip install -e ".[dev,mcp]"

# Record a failing script
ghosttrace run examples/broken_checkout/checkout.py
ghosttrace report

# Interactive cockpit (fits your terminal)
ghosttrace ui

# Pytest workflow
cd examples/pytest_demo
pytest --ghosttrace -v
ghosttrace report

# Compare two sessions
ghosttrace compare <pass_session_id> <fail_session_id>
```

## Cockpit UI

```powershell
ghosttrace ui
```

Opens the local debugging cockpit: sessions rail, source + inline values, trace explorer, variables, timeline, pass/fail diff, insights, and quick actions.

| Key | Action |
|-----|--------|
| `F5` | Refresh sessions |
| `Ctrl+D` | Focus Trace Diff |
| `Ctrl+E` | Open failure in editor |
| `Q` | Quit |

## MCP (agents)

```powershell
ghosttrace mcp
```

Read-only tools: `list_sessions`, `get_latest_trace`, `get_exception_context`, `get_call_chain`, `get_variable_history`, `compare_traces`, `get_first_divergence`.

See [docs/mcp.md](docs/mcp.md) and [.cursor/mcp.json](.cursor/mcp.json).

## IDE extension

```powershell
cd extension
npm install
npm run compile
```

Then load the `extension` folder in VS Code/Cursor and run **GhostTrace: Refresh Latest Session**.

## Security

- Local-only storage under `.ghosttrace/sessions/`
- Secret-name + value-pattern redaction before disk
- No `repr()` / property walking on arbitrary objects
- MCP cannot shell out or write files

Details: [docs/SECURITY.md](docs/SECURITY.md)

## Project layout

```
ghosttrace/          # Python package (runtime, engine, CLI, TUI, MCP)
extension/           # VS Code / Cursor extension
examples/            # broken + passing checkout, pytest demo
tests/               # unit + integration + security
docs/                # MCP, security, launch notes
```

## Principles

Local-first · Privacy by default · Evidence-backed analysis · Bounded recording · Transparent limitations

## License

MIT
