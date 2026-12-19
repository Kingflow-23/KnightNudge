"""Test account registration and login-session persistence."""

from datetime import timedelta

import pytest

from src.memory.models import utc_now
from src.memory.passwords import hash_password
from src.memory.repository import (
    MemoryRepository,
    UsernameUnavailableError,
)


def test_register_account_rejects_duplicate_username(database):
    repository = MemoryRepository(database)
    password_hash = hash_password("a-private-password")

    learner_id = repository.register_account("alice", password_hash)

    profile = repository.get_profile_by_username("alice")
    assert profile is not None
    assert profile.learner_id == learner_id
    assert profile.password_hash == password_hash
    with pytest.raises(UsernameUnavailableError):
        repository.register_account("alice", password_hash)


def test_each_account_receives_a_separate_profile(database):
    repository = MemoryRepository(database)

    alice_id = repository.register_account(
        "alice",
        hash_password("alice-private-password"),
    )
    bob_id = repository.register_account(
        "bob",
        hash_password("bob-private-password"),
    )

    assert alice_id != bob_id
    assert repository.get_profile_by_username("alice").learner_id == alice_id
    assert repository.get_profile_by_username("bob").learner_id == bob_id


def test_auth_sessions_expire_and_can_be_revoked(database):
    repository = MemoryRepository(database)
    learner_id = repository.register_account(
        "alice",
        hash_password("a-private-password"),
    )
    now = utc_now()

    repository.create_auth_session(
        learner_id,
        "active-token-hash",
        now + timedelta(days=1),
    )
    repository.create_auth_session(
        learner_id,
        "expired-token-hash",
        now - timedelta(seconds=1),
    )

    assert (
        repository.find_learner_id_for_auth_session("active-token-hash") == learner_id
    )
    assert repository.find_learner_id_for_auth_session("expired-token-hash") is None

    repository.revoke_auth_session("active-token-hash")
    assert repository.find_learner_id_for_auth_session("active-token-hash") is None
