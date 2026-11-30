"""Unit tests for security: Argon2id hashing and JWT."""

import pytest

from app.utils.security import hash_password, verify_password, create_access_token, decode_access_token


def test_hash_and_verify_password():
    hashed = hash_password("Password123!")
    assert verify_password("Password123!", hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_create_and_decode_token():
    token = create_access_token("123e4567-e89b-12d3-a456-426614174000")
    assert isinstance(token, str)
    decoded = decode_access_token(token)
    assert str(decoded) == "123e4567-e89b-12d3-a456-426614174000"


def test_decode_invalid_token():
    assert decode_access_token("not-a-valid-token") is None
    assert decode_access_token("") is None
