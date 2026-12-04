# GhostTrace

**Don't guess what your code did. See the evidence.**

Local-first runtime intelligence for Python developers and AI coding agents.

```bash
pip install -e ".[dev]"
ghosttrace run examples/broken_checkout/checkout.py
ghosttrace inspect
```

## Status

- [x] **Phase 1 — Runtime foundation** — events, settrace tracer, bootstrap, JSONL, call tree, CLI
- [x] **Phase 2 — Flight recorder + security** — bounded buffer, safe snapshots, redaction, benchmarks
- [x] **Phase 3 — Exception investigation + CLI** — report/clean, assertion vs exception, heuristics
- [x] **Phase 4 — IDE extension** — VS Code inline values, failure/timeline/variables views
- [x] **Phase 5 — pytest plugin** — `pytest --ghosttrace` per-test failure sessions
- [x] **Phase 6 — Trace diff** — `ghosttrace compare` pass vs fail / first divergence
- [x] **Phase 7 — MCP server** — read-only tools for coding agents (`ghosttrace mcp`)
- [x] **Phase 8 — Hardening / launch** — cockpit TUI, security docs, demo checklist

```bash
pip install -e ".[dev,mcp]"
ghosttrace run examples/broken_checkout/checkout.py
ghosttrace ui          # cyberpunk cockpit (mockup UI)
pytest examples/pytest_demo --ghosttrace
ghosttrace mcp         # agent evidence (stdio)
```

### Cockpit UI

`ghosttrace ui` opens the full debugging cockpit from the product mockup: sessions rail, source + inline values, trace explorer, variables, timeline, pass/fail diff, insights, quick actions, hotkeys.

### MCP (agents)

```powershell
pip install -e ".[mcp]"
ghosttrace mcp
```

See [docs/mcp.md](docs/mcp.md), [docs/SECURITY.md](docs/SECURITY.md), [docs/LAUNCH.md](docs/LAUNCH.md).

### IDE extension

```powershell
cd extension
npm install
npm run compile
```

Open the repo in VS Code/Cursor, run **GhostTrace: Refresh Latest Session** after `ghosttrace run`.

## Principles

Local-first · Privacy by default · Evidence-backed analysis · Bounded recording · Transparent limitations
