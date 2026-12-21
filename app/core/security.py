from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Any
import jwt
from pwdlib import PasswordHash
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from app.core.config import settings
from app.database.mongo import db
from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

_password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def hash_password(password: str) -> str:
    return _password_hash.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)

def create_access_token(user_id: str, client_id: str, role: str = "owner") -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": user_id, "client_id": client_id, "role": role, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                          options={"require": ["exp", "sub", "client_id"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    client_id = payload.get("client_id")
    if not isinstance(user_id, str) or not isinstance(client_id, str) or not (
        ObjectId.is_valid(user_id) and ObjectId.is_valid(client_id)
    ):
        raise HTTPException(status_code=401, detail="Invalid authentication token")
    database = db()
    user = await database.users.find_one({"_id": ObjectId(user_id), "client_id": client_id})
    client = await database.clients.find_one({"_id": ObjectId(client_id)}, {"active": 1})
    if not user or not user.get("active", user.get("is_active", False)) or not client:
        raise HTTPException(status_code=401, detail="User not found or disabled")
    if client.get("active", True) is False and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Client account is disabled")
    user["id"] = str(user.pop("_id"))
    user.pop("password_hash", None)
    return user

async def limit_auth_attempts(action: str, email: str, *, limit: int, window_seconds: int) -> None:
    """Share per-account attempt limits across API instances using expiring MongoDB buckets."""
    timestamp = int(datetime.now(timezone.utc).timestamp())
    window = timestamp // window_seconds
    email_key = sha256(email.encode("utf-8")).hexdigest()
    key = {"_id": f"{action}:{email_key}:{window}"}
    ends_at = (window + 1) * window_seconds
    windows = db().auth_rate_windows
    updates = {"$inc": {"attempts": 1},
               "$setOnInsert": {"expires_at": datetime.fromtimestamp(ends_at, timezone.utc)}}
    try:
        counter = await windows.find_one_and_update(
            key, updates, upsert=True, return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        counter = await windows.find_one_and_update(
            key, updates, return_document=ReturnDocument.AFTER,
        )
    if counter is None or counter["attempts"] > limit:
        raise HTTPException(429, "Too many attempts. Try again shortly.",
                            headers={"Retry-After": str(max(1, ends_at - timestamp))})


async def get_client_id(current_user: dict = Depends(get_current_user)) -> str:
    return current_user["client_id"]

async def get_admin_user(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
