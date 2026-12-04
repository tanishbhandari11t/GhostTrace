# GhostTrace Security & Privacy

Local-first is a product requirement. Core recording never requires an account, API key, or network.

## What we capture

- Function call / return / exception events
- Bounded local-variable snapshots on failure
- Session metadata (paths, timestamps, exit codes)

## What we refuse

- Arbitrary `repr()` / property access on user objects
- Exact-type subclasses of list/dict/set (custom `__iter__` / `__getitem__`)
- `os.environ` by identity
- Secret-like names and high-confidence secret value patterns
- Unbounded collections / deep object graphs

## Redaction

Redaction runs **before** persistence. See `ghosttrace/security/`.

Persistence tests scan session files for known plaintext secrets.

## MCP

The MCP server is **read-only**: no shell, no writes, no source upload. Session IDs must match `gt_[0-9a-f]{8}`.

## Limits

Value-pattern redaction is best-effort. Unknown secret shapes under benign names can slip — keep the persistence scan in CI and expand patterns as needed.
