"""Test profile responses do not disclose stored password hashes."""

import pytest
from pydantic import ValidationError

from src.api.routes import CredentialsRequest
from src.memory.models import LearnerProfile


def test_credentials_require_a_valid_username_and_password():
    credentials = CredentialsRequest(username="Chess.Player", password="secure-pass")

    assert credentials.username == "Chess.Player"

    with pytest.raises(ValidationError):
        CredentialsRequest(username="invalid username", password="secure-pass")
    with pytest.raises(ValidationError):
        CredentialsRequest(username="player", password="short")


def test_profile_payload_does_not_expose_password_hash():
    profile = LearnerProfile(
        learner_id="learner-1",
        password_hash="stored-hash-must-not-be-returned",
    )

    payload = profile.to_payload()

    assert "password_hash" not in payload
    assert "stored-hash-must-not-be-returned" not in str(payload)
