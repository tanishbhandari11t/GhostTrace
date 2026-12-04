# GhostTrace VS Code Extension

IDE-first surface for GhostTrace runtime evidence.

## Features (Phase 4)

- **Sessions** view — local `.ghosttrace/sessions/`
- **Failure** panel — kind, exception, call chain, heuristics
- **Variables** — captured locals (redacted values stay redacted)
- **Timeline** — recent events before failure
- **Inline values** — native editor decorations next to source lines
- **Jump to failure** / event source navigation
- **Run Current File** via the GhostTrace CLI

No custom webview in v0.1 — native TreeView + `TextEditorDecorationType` only.

## Requirements

1. Python package installed and `ghosttrace` on PATH (or set `ghosttrace.cliPath`)
2. Open the project folder that contains `.ghosttrace/` after a run

## Develop

```powershell
cd extension
npm install
npm run compile
```

Then in VS Code: **Extensions: Install from Location…** → select this `extension` folder, or use an Extension Development Host (`F5` with a launch config).

## Commands

| Command | Action |
|---------|--------|
| GhostTrace: Refresh Latest Session | Reload latest trace + decorations |
| GhostTrace: Run Current File | `ghosttrace run <file>` in a terminal |
| GhostTrace: Show Investigation Report | Open report JSON |
| GhostTrace: Jump to Failure Location | Open failure file:line |
| GhostTrace: Clear Inline Values | Remove decorations |
