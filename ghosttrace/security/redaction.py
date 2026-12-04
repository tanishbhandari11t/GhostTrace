"""Secret redaction — names and value patterns, applied before persistence."""

from __future__ import annotations

import re

REDACTED = "********"

# Match common secret-bearing identifiers (case-insensitive).
_SECRET_NAME_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"^password$",
        r"^passwd$",
        r"^pwd$",
        r"^passphrase$",
        r"^secret$",
        r"^secrets?$",
        r".*_secret$",
        r"^secret_.*",
        r"^api[_-]?key$",
        r".*_api[_-]?key$",
        r"^access[_-]?token$",
        r"^refresh[_-]?token$",
        r"^auth[_-]?token$",
        r"^id[_-]?token$",
        r"^bearer$",
        r"^authorization$",
        r"^private[_-]?key$",
        r"^client[_-]?secret$",
        r"^aws[_-]?secret.*",
        r"^aws[_-]?access[_-]?key.*",
        r"^session[_-]?id$",
        r"^csrf[_-]?token$",
        r"^credential.*",
        r".*_password$",
        r".*_token$",
        r".*_secret_key$",
        r"^token$",
        r"^auth$",
    )
)

# Never capture these names even if they look like ordinary locals.
_BLOCKED_NAMES = frozenset(
    {
        "environ",
        "os.environ",
        "_environ",
        "env",
        "environment",
        "os_environ",
    }
)

# High-confidence secret *values* — redact even when the variable name is boring.
_SECRET_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"AKIA[0-9A-Z]{16}",  # AWS access key id
        r"(?i)aws[_-]?secret[_-]?access[_-]?key\s*[:=]\s*\S+",
        r"ghp_[A-Za-z0-9_]{20,}",  # GitHub PAT
        r"github_pat_[A-Za-z0-9_]{20,}",
        r"sk_live_[A-Za-z0-9]{16,}",  # Stripe
        r"sk_test_[A-Za-z0-9]{16,}",
        r"xox[baprs]-[A-Za-z0-9-]{10,}",  # Slack
        r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*",
        r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",  # JWT
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        # Long high-entropy hex blobs often used as raw tokens.
        r"(?i)(?:token|key|secret)\s*[:=]\s*[A-Za-z0-9_\-]{16,}",
    )
)


def is_secret_name(name: str) -> bool:
    """Return True if *name* looks like a credential / secret identifier."""
    if not name:
        return False
    if name in _BLOCKED_NAMES:
        return True
    return any(p.search(name) for p in _SECRET_NAME_PATTERNS)


def looks_like_secret_value(value: object) -> bool:
    """Return True if a string value matches a known secret pattern."""
    if not isinstance(value, str):
        return False
    if len(value) < 8:
        return False
    return any(p.search(value) for p in _SECRET_VALUE_PATTERNS)


def redact_if_secret(name: str, value: object) -> tuple[object, bool]:
    """Return ``(value_or_redacted, was_redacted)``."""
    if is_secret_name(name) or looks_like_secret_value(value):
        return REDACTED, True
    return value, False


def scrub_text(text: str) -> str:
    """Redact secret-shaped substrings inside free-form text (e.g. exception messages)."""
    if not text:
        return text
    scrubbed = text
    for pattern in _SECRET_VALUE_PATTERNS:
        scrubbed = pattern.sub(REDACTED, scrubbed)
    return scrubbed
