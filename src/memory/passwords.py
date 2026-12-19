"""Hash and verify learner passwords without storing plaintext.

An encoded hash has this shape::

    pbkdf2_sha256$<iterations>$<base64-salt>$<base64-digest>

For example:

    pbkdf2_sha256$600000$<16-byte-random-salt>$<32-byte-digest>

The salt is different for every call to :func:`hash_password`. The password
is encoded as UTF-8 and processed with PBKDF2-SHA256; the plaintext password
is never included in the returned string or stored database field.
"""

import base64
import binascii
import hashlib
import hmac
import secrets

# Identifier embedded in stored hashes so verification rejects values produced
# by a different password algorithm.
_ALGORITHM = "pbkdf2_sha256"

# Work factor used for both hashing and verification. Increasing this value
# strengthens resistance to brute-force guesses but makes every login slower.
# It should be tuned by benchmarking supported application hardware.
_ITERATIONS = 600_000

# Each salt is 16 random bytes. Equal passwords therefore produce different
# hashes, and an attacker cannot reuse a hash across the entire database.
_SALT_BYTES = 16

# SHA-256 produces a 32-byte derived key for the stored password digest.
_HASH_BYTES = 32


def hash_password(password: str) -> str:
    """Create a new random-salt PBKDF2-SHA256 password hash.

    Password length is measured in Unicode characters, not in UTF-8 bytes.
    The returned value can safely be stored in place of the plaintext password.

    Example:

        >>> hash_password("correct-horse")
        'pbkdf2_sha256$600000$<random-Base64-salt>$<Base64-digest>'

    Args:
        password: A string containing 8 through 128 characters.

    Returns:
        A string in ``pbkdf2_sha256$iterations$salt$digest`` format.

    Raises:
        ValueError: If ``password`` is not a string or is outside the length
            limits.
    """
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError("Password must contain between 8 and 128 characters.")

    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _ITERATIONS,
        dklen=_HASH_BYTES,
    )
    salt_text = base64.b64encode(salt).decode("ascii")
    digest_text = base64.b64encode(digest).decode("ascii")
    return f"{_ALGORITHM}${_ITERATIONS}${salt_text}${digest_text}"


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a password against an encoded hash.

    The function validates the algorithm, work factor, Base64 encodings, and
    decoded salt/digest lengths before comparing the digests with
    :func:`hmac.compare_digest`. A match means the candidate password produces
    the same derived key; invalid input and mismatches both return ``False``.

    Examples:

        >>> encoded = hash_password("correct-horse")
        >>> verify_password("correct-horse", encoded)
        True
        >>> verify_password("wrong-password", encoded)
        False

    Args:
        password: The candidate password.
        encoded_hash: A value returned by :func:`hash_password`.

    Returns:
        ``True`` if the candidate password is valid; otherwise ``False``.
    """
    if (
        not isinstance(password, str)
        or not 8 <= len(password) <= 128
        or not isinstance(encoded_hash, str)
    ):
        return False

    try:
        algorithm, iteration_text, salt_text, digest_text = encoded_hash.split("$")
        if algorithm != _ALGORITHM or int(iteration_text) != _ITERATIONS:
            return False
        salt = base64.b64decode(salt_text, validate=True)
        expected_digest = base64.b64decode(digest_text, validate=True)
    except (binascii.Error, ValueError, TypeError):
        return False

    if len(salt) != _SALT_BYTES or len(expected_digest) != _HASH_BYTES:
        return False
    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _ITERATIONS,
        dklen=_HASH_BYTES,
    )
    return hmac.compare_digest(actual_digest, expected_digest)
