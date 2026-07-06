"""Tests for the password hashing and verification helpers."""

from src.config.software.security import SecuritySettings


def test_hash_is_deterministic():
    """Hashing the same password twice yields the same hash."""
    assert SecuritySettings.hash_password("secret") == SecuritySettings.hash_password("secret")


def test_hash_is_hex_sha256():
    """A SHA-256 hex digest is 64 characters long."""
    digest = SecuritySettings.hash_password("anything")
    assert len(digest) == 64
    int(digest, 16)  # must be valid hexadecimal


def test_verify_correct_password():
    digest = SecuritySettings.hash_password("correct-horse")
    assert SecuritySettings.verify_password("correct-horse", digest) is True


def test_verify_wrong_password():
    digest = SecuritySettings.hash_password("correct-horse")
    assert SecuritySettings.verify_password("wrong", digest) is False


def test_different_passwords_produce_different_hashes():
    assert SecuritySettings.hash_password("a") != SecuritySettings.hash_password("b")


def test_default_password_roundtrip():
    """The default password verifies against its generated hash."""
    default_hash = SecuritySettings.generate_default_password_hash()
    assert SecuritySettings.verify_password(SecuritySettings.PASSWORD, default_hash) is True
