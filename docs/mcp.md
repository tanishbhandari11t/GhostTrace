# GhostTrace MCP

Read-only runtime evidence for Cursor / Claude Code / other MCP clients.

## Install

```powershell
pip install -e ".[mcp]"
# or
pip install "mcp>=1.2,<2"
```

## Run

```powershell
ghosttrace mcp
# or
ghosttrace-mcp
```

## Cursor config

Add to your MCP settings (path will vary by Cursor version):

```json
{
  "mcpServers": {
    "ghosttrace": {
      "command": "C:\\Users\\tanis\\Desktop\\GhostTrace\\.venv\\Scripts\\ghosttrace-mcp.exe",
      "args": [],
      "env": {
        "GHOSTTRACE_SESSIONS": "C:\\Users\\tanis\\Desktop\\GhostTrace\\.ghosttrace\\sessions"
      }
    }
  }
}
```

Or via the CLI entry:

```json
{
  "mcpServers": {
    "ghosttrace": {
      "command": "C:\\Users\\tanis\\Desktop\\GhostTrace\\.venv\\Scripts\\python.exe",
      "args": ["-m", "ghosttrace.mcp.server"],
      "env": {
        "GHOSTTRACE_SESSIONS": "C:\\Users\\tanis\\Desktop\\GhostTrace\\.ghosttrace\\sessions"
      }
    }
  }
}
```

Point `GHOSTTRACE_SESSIONS` at the project’s `.ghosttrace/sessions` folder after you run tests or `ghosttrace run`.

## Tools (all read-only)

| Tool | Purpose |
|------|---------|
| `list_sessions` | List local sessions |
| `get_latest_trace` | Latest investigation summary |
| `get_exception_context` | Failure details |
| `get_call_chain` | Call chain / tree |
| `get_variable_history` | Captured locals |
| `compare_traces` | Full pass vs fail diff |
| `get_first_divergence` | Earliest meaningful divergence |

## Security

- No shell execution
- No file writes
- No source upload
- Session IDs must match `gt_[0-9a-f]{8}`
