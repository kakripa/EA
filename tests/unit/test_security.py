"""Unit tests for credential encryption, password hashing, and log secret redaction."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from app.core.exceptions import SecurityError
from app.core.security import (
    CredentialCipher,
    generate_encryption_key,
    hash_password,
    verify_password,
)
from app.monitoring.logging import configure_logging


@pytest.mark.unit
def test_credential_cipher_round_trip() -> None:
    key = generate_encryption_key()
    cipher = CredentialCipher(key)
    ciphertext = cipher.encrypt("deriv_demo_secret_token_123")
    assert ciphertext != "deriv_demo_secret_token_123"
    assert cipher.decrypt(ciphertext) == "deriv_demo_secret_token_123"


@pytest.mark.unit
def test_credential_cipher_rejects_wrong_key() -> None:
    cipher_a = CredentialCipher(generate_encryption_key())
    cipher_b = CredentialCipher(generate_encryption_key())
    ciphertext = cipher_a.encrypt("secret_value")
    with pytest.raises(SecurityError):
        cipher_b.decrypt(ciphertext)


@pytest.mark.unit
def test_password_hashing_and_verification() -> None:
    encoded = hash_password("StrongDemoPass!2026")
    assert encoded.startswith("scrypt$")
    assert verify_password("StrongDemoPass!2026", encoded) is True
    assert verify_password("WrongPassword", encoded) is False


@pytest.mark.unit
def test_logging_redacts_secrets_in_file_output(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    logger = configure_logging(log_level="INFO", log_dir=log_dir, log_filename="audit.log")
    logger.info(
        "Connecting with token=super_secret_token_999",
        extra={"api_token": "raw_token_abc", "password": "raw_password"},
    )
    content = (log_dir / "audit.log").read_text(encoding="utf-8")
    assert "super_secret_token_999" not in content
    assert "raw_token_abc" not in content
    assert "raw_password" not in content
    assert "***REDACTED***" in content
