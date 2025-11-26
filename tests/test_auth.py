"""Session-token unit tests (no services)."""

from __future__ import annotations

import time

import pytest

from app.auth import InvalidToken, mint_session, verify_session


def _settings(ttl: int = 3600):
    from app.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    s.auth_secret = "unit-test-secret"
    s.session_ttl_seconds = ttl
    return s


def test_mint_and_verify_roundtrip():
    s = _settings()
    session = mint_session(s)
    assert session.subject.startswith("web-")
    assert verify_session(s, session.token) == session.subject


def test_explicit_subject_is_preserved():
    s = _settings()
    session = mint_session(s, subject="alice")
    assert verify_session(s, session.token) == "alice"


def test_tampered_token_is_rejected():
    s = _settings()
    token = mint_session(s).token
    with pytest.raises(InvalidToken):
        verify_session(s, token + "x")


def test_wrong_secret_is_rejected():
    s = _settings()
    token = mint_session(s).token
    s.auth_secret = "a-different-secret"
    with pytest.raises(InvalidToken):
        verify_session(s, token)


def test_expired_token_is_rejected():
    s = _settings(ttl=-1)  # already expired
    token = mint_session(s).token
    time.sleep(0.01)
    with pytest.raises(InvalidToken):
        verify_session(s, token)


def test_garbage_is_rejected():
    s = _settings()
    with pytest.raises(InvalidToken):
        verify_session(s, "not-a-jwt")
