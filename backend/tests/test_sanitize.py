from __future__ import annotations

from repo_doctor.sanitize import (contains_secret_pattern, fingerprint,
                                  is_placeholder, redact_evidence, redact_text)

RAW_GITHUB = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
RAW_OPENAI = "sk-proj-" + "Ab9" * 18
RAW_AWS = "AKIA" + "IOSFODNN7EXAMPLE"


def test_secret_patterns_are_redacted():
    text = f"token={RAW_GITHUB} key={RAW_OPENAI} aws={RAW_AWS}"
    cleaned = redact_text(text)
    assert RAW_GITHUB not in cleaned
    assert RAW_OPENAI not in cleaned
    assert RAW_AWS not in cleaned
    assert "[REDACTED:" in cleaned


def test_placeholders_are_not_treated_as_secrets():
    assert is_placeholder("your-api-key-here")
    assert is_placeholder("${API_KEY}")
    assert is_placeholder("os.environ['TOKEN']")
    assert not is_placeholder("a-real-looking-literal-123")


def test_generic_assignment_value_is_redacted_in_evidence():
    cleaned = redact_evidence('DATABASE_PASSWORD = "correct-horse-battery-staple-42"')
    assert "correct-horse-battery-staple-42" not in cleaned
    assert "[REDACTED]" in cleaned


def test_fingerprint_is_stable_and_not_reversible():
    first = fingerprint(RAW_AWS)
    assert first == fingerprint(RAW_AWS)
    assert len(first) == 10
    assert RAW_AWS not in first


def test_detection_helper():
    assert contains_secret_pattern(RAW_GITHUB)
    assert not contains_secret_pattern("nothing sensitive here")
