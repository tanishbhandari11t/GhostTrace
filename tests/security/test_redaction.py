"""Secret redaction tests."""

from __future__ import annotations

from ghosttrace.security.redaction import (
    REDACTED,
    is_secret_name,
    looks_like_secret_value,
    redact_if_secret,
    scrub_text,
)


def test_secret_names_detected():
    assert is_secret_name("password")
    assert is_secret_name("api_key")
    assert is_secret_name("API_KEY")
    assert is_secret_name("access_token")
    assert is_secret_name("client_secret")
    assert is_secret_name("db_password")
    assert is_secret_name("token")


def test_safe_names_pass():
    assert not is_secret_name("subtotal")
    assert not is_secret_name("user_id")
    assert not is_secret_name("amount")


def test_redact_if_secret():
    value, redacted = redact_if_secret("password", "hunter2")
    assert redacted is True
    assert value == REDACTED
    value, redacted = redact_if_secret("subtotal", 1200)
    assert redacted is False
    assert value == 1200


def test_environ_blocked():
    assert is_secret_name("environ")
    assert is_secret_name("environment")


def test_value_patterns():
    assert looks_like_secret_value("sk_live_51HABCDEFGHIJKLMNO")
    assert looks_like_secret_value("ghp_abcdefghijklmnopqrstuvwxyz0123456789")
    assert not looks_like_secret_value("hello")


def test_scrub_text_redacts_embedded_secrets():
    msg = "failed with key sk_live_51HABCDEFGHIJKLMNO in request"
    out = scrub_text(msg)
    assert "sk_live_51HABCDEFGHIJKLMNO" not in out
    assert REDACTED in out
