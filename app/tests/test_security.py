from app.core.security import hash_password, verify_password, create_access_token, decode_access_token


def test_password_hash_roundtrip():
    password = "StrongPass123!"
    hashed = hash_password(password)
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong", hashed)


def test_jwt_roundtrip():
    token = create_access_token("u1", "c1")
    payload = decode_access_token(token)
    assert payload["sub"] == "u1"
    assert payload["client_id"] == "c1"


def test_signed_token_without_expiry_is_rejected():
    import jwt
    import pytest
    from fastapi import HTTPException
    from app.core.config import settings

    token = jwt.encode({"sub": "u1", "client_id": "c1"}, settings.jwt_secret,
                       algorithm=settings.jwt_algorithm)
    with pytest.raises(HTTPException) as rejected:
        decode_access_token(token)
    assert rejected.value.status_code == 401
