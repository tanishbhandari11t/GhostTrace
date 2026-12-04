# GhostTrace Launch Checklist (Phase 8)

## Install

```powershell
cd GhostTrace
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,mcp]"
```

## Demo script (90 seconds)

```powershell
# 1. Script failure
ghosttrace run examples\broken_checkout\checkout.py
ghosttrace report

# 2. Pass vs fail diff
ghosttrace run examples\passing_checkout\checkout.py
ghosttrace sessions
ghosttrace compare <pass_id> <fail_id>

# 3. Pytest
cd examples\pytest_demo
pytest --ghosttrace -v
ghosttrace report

# 4. Cockpit UI
cd ..\..
ghosttrace ui

# 5. MCP (stdio — for Cursor)
ghosttrace mcp
```

## Cockpit UI

`ghosttrace ui` opens the cyberpunk debugging cockpit (Textual): sidebar sessions, code + inline values, trace explorer, variables, timeline, trace diff, insights, quick actions.

## Extension

```powershell
cd extension
npm install
npm run compile
```

## Verify

```powershell
pytest -q
python benchmarks\benchmark_recorder.py
python benchmarks\benchmark_runtime.py
```

## Distribution targets

| Channel | Artifact |
|---------|----------|
| PyPI | `pip install ghosttrace` |
| Open VSX | IDE extension |
| GitHub | Source + issues |
| MCP | `.cursor/mcp.json` / docs/mcp.md |
