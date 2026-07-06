"""
SecuritySettings - Authentication and lockout settings for the kiosk.

Passwords are never stored in plain text. Only a salted SHA-256 hash is kept.
"""

import hashlib


class SecuritySettings:
    """Security-related constants and password helpers."""

    # Maximum number of failed login attempts before a lockout
    MAX_LOGIN_ATTEMPTS = 3

    # Lockout duration after too many failed attempts (seconds)
    LOCKOUT_TIME = 300  # 5 minutes

    # Session timeout (seconds)
    SESSION_TIMEOUT = 1800  # 30 minutes

    # IMPORTANT: change this salt before deploying. If you change it, every
    # previously generated password hash becomes invalid and must be regenerated.
    # The same value is duplicated in tools/src/ConfigEditor.py so the standalone
    # editor produces matching hashes - keep them in sync.
    PASSWORD_SALT = "kiosk-mode-default-salt-change-me"

    # Default admin password used until the operator sets their own.
    # CHANGE THIS before going to production.
    PASSWORD = "admin"

    @staticmethod
    def hash_password(password: str) -> str:
        """
        Hash a password using salted SHA-256.

        Args:
            password: Plain-text password.

        Returns:
            The hash as a hex string.
        """
        salted = f"{SecuritySettings.PASSWORD_SALT}{password}"
        return hashlib.sha256(salted.encode("utf-8")).hexdigest()

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        """
        Verify a plain-text password against a stored hash.

        Args:
            password: Plain-text password to check.
            password_hash: Previously stored password hash.

        Returns:
            True if the password matches.
        """
        return SecuritySettings.hash_password(password) == password_hash

    @staticmethod
    def generate_default_password_hash() -> str:
        """Return the hash of the built-in default password."""
        return SecuritySettings.hash_password(SecuritySettings.PASSWORD)
