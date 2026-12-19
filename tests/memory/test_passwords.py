"""Test secure password hashing for learner profiles."""

import pytest

from src.memory.passwords import hash_password, verify_password


def test_password_hash_is_salted_and_verifies_password():
    first_hash = hash_password("correct-horse")
    second_hash = hash_password("correct-horse")

    assert first_hash != second_hash
    assert verify_password("correct-horse", first_hash)
    assert not verify_password("wrong-password", first_hash)


@pytest.mark.parametrize("password", ["", "short", "x" * 129])
def test_hash_password_rejects_passwords_outside_length_limits(password):
    with pytest.raises(ValueError, match="between 8 and 128"):
        hash_password(password)


def test_verify_password_rejects_malformed_hash():
    assert not verify_password("correct-horse", "not-a-password-hash")


@pytest.mark.parametrize(
    "encoded_hash",
    [
        "pbkdf2_sha256$600000$%%%$%%%",
        "pbkdf2_sha256$600000$AA==$AAAA",
        "unknown$600000$AAAA$AAAA",
    ],
)
def test_verify_password_rejects_malformed_encoded_values(encoded_hash):
    assert not verify_password("correct-horse", encoded_hash)
