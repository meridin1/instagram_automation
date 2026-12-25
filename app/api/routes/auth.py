from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pymongo.errors import DuplicateKeyError

from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    load_current_user,
    verify_password,
)
from app.core.config import settings
from app.database.mongo import db
from app.models.schemas import RegisterRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _normalize_instagram_username(username: str | None) -> str | None:
    if not username:
        return None
    value = username.strip().lstrip("@").lower()
    return value or None


@router.post("/register")
async def register(payload: RegisterRequest):
    """Submit a client application. A client workspace is created only after admin approval."""
    database = db()
    email = _normalize_email(str(payload.email))
    instagram_username = _normalize_instagram_username(payload.instagram_username)

    # Approved accounts cannot re-register; pending requests return a friendly status
    # instead of creating another admin notification/application.
    if await database.users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in.")
    existing = await database.signup_applications.find_one({"email": email, "status": {"$in": ["pending", "approving"]}})
    if existing:
        return {
            "status": "pending",
            "message": "An application with this email is already pending. Please wait for Meridin admin approval.",
            "email": email,
        }
    if instagram_username and await database.clients.find_one({"instagram_username": instagram_username}):
        raise HTTPException(status_code=409, detail="Instagram username is already registered")

    now = datetime.now(timezone.utc)
    application = {
        "brand_name": payload.resolved_name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "instagram_username": instagram_username,
        "business_information": payload.business_information.strip(),
        "location": payload.location.strip(),
        "delivery_information": payload.delivery_information.strip(),
        "business_hours": payload.business_hours.strip(),
        "language": payload.language.strip() or "English",
        "tone": payload.tone.strip() or "Friendly",
        "automation_enabled": payload.automation_enabled,
        "llm_enabled": payload.llm_enabled,
        "status": "pending",
        "created_at": now,
        "updated_at": now,
    }
    try:
        await database.signup_applications.insert_one(application)
    except DuplicateKeyError:
        # Handles two near-simultaneous submissions for the same normalized email.
        existing = await database.signup_applications.find_one({"email": email, "status": {"$in": ["pending", "approving"]}})
        if existing:
            return {
                "status": "pending",
                "message": "An application with this email is already pending. Please wait for Meridin admin approval.",
                "email": email,
            }
        if await database.users.find_one({"email": email}):
            raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in.")
        raise HTTPException(status_code=409, detail="An application for this email already exists. Please contact Meridin support.")

    return {
        "status": "pending",
        "message": "Your application has been submitted and is waiting for admin approval. You can sign in after it is approved.",
        "email": email,
    }


async def _authenticate(form_data: OAuth2PasswordRequestForm) -> dict:
    database = db()
    email = _normalize_email(form_data.username)
    user = await database.users.find_one({"email": email})

    if not user or not user.get("active", user.get("is_active", True)):
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})

    password_hash = user.get("password_hash")
    if not password_hash:
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})

    try:
        valid = verify_password(form_data.password, password_hash)
    except Exception:
        valid = False

    if not valid:
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})

    return user


@router.post("/login")
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = await _authenticate(form_data)
    client_id = str(user["client_id"])
    return {
        "access_token": create_access_token(str(user["_id"]), client_id, user.get("role", "owner")),
        "token_type": "bearer",
        "client_id": client_id,
    }


Dashboard = Literal["client", "admin"]
SESSION_SECONDS = 30 * 24 * 60 * 60


def _session_cookie(dashboard: Dashboard) -> str:
    return f"meridin_{dashboard}_session"


def _session_path(dashboard: Dashboard) -> str:
    return f"/api/auth/session/{dashboard}"


def _browser_session_request(request: Request) -> None:
    # The custom header and fetch metadata prevent a cross-site form or script
    # from establishing, refreshing, or revoking a browser's session.
    origin = request.headers.get("Origin")
    host = request.headers.get("Host", "")
    if (
        request.headers.get("X-Meridin-Session") != "1"
        or request.headers.get("Sec-Fetch-Site") not in (None, "same-origin")
        or (origin and origin.casefold() not in (f"https://{host.casefold()}", f"http://{host.casefold()}"))
    ):
        raise HTTPException(403, "This action must come from the Meridin dashboard")


def _check_dashboard_role(dashboard: Dashboard, user: dict) -> None:
    if (user.get("role") == "admin") != (dashboard == "admin"):
        raise HTTPException(403, "Sign in from the dashboard for your account type")


def _access_response(user: dict) -> dict:
    return {
        "access_token": create_access_token(user["id"], user["client_id"], user.get("role", "owner"), expires_minutes=15),
        "token_type": "bearer",
    }


def _has_secure_transport(request: Request) -> bool:
    return settings.app_env.strip().casefold() == "production" or request.url.scheme == "https"


def _session_digest(cookie: str) -> str:
    return sha256(cookie.encode()).hexdigest()


@router.post("/session/{dashboard}/login")
async def dashboard_login(
    dashboard: Dashboard, request: Request, response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    _browser_session_request(request)
    authenticated = await _authenticate(form_data)
    user = await load_current_user(str(authenticated["_id"]), str(authenticated["client_id"]))
    _check_dashboard_role(dashboard, user)
    raw = token_urlsafe(32)
    previous = request.cookies.get(_session_cookie(dashboard))
    if previous:
        await db().dashboard_sessions.delete_one({"_id": _session_digest(previous), "dashboard": dashboard})
    await db().dashboard_sessions.insert_one({
        "_id": _session_digest(raw), "dashboard": dashboard,
        "user_id": user["id"], "client_id": user["client_id"],
        "expires_at": datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS),
    })
    response.set_cookie(
        _session_cookie(dashboard), raw, max_age=SESSION_SECONDS, httponly=True,
        secure=_has_secure_transport(request), samesite="strict", path=_session_path(dashboard),
    )
    response.headers["Cache-Control"] = "no-store"
    return _access_response(user)


@router.post("/session/{dashboard}/refresh")
async def refresh_dashboard_session(dashboard: Dashboard, request: Request, response: Response):
    _browser_session_request(request)
    cookie = request.cookies.get(_session_cookie(dashboard))
    session = await db().dashboard_sessions.find_one({
        "_id": _session_digest(cookie), "dashboard": dashboard,
        "expires_at": {"$gt": datetime.now(timezone.utc)},
    }) if cookie else None
    if not session:
        raise HTTPException(401, "Sign in to continue")
    user = await load_current_user(session["user_id"], session["client_id"])
    _check_dashboard_role(dashboard, user)
    response.headers["Cache-Control"] = "no-store"
    return _access_response(user)


@router.post("/session/{dashboard}/logout", status_code=204)
async def logout_dashboard_session(dashboard: Dashboard, request: Request, response: Response):
    _browser_session_request(request)
    cookie = request.cookies.get(_session_cookie(dashboard))
    if cookie:
        await db().dashboard_sessions.delete_one({"_id": _session_digest(cookie), "dashboard": dashboard})
    response.delete_cookie(
        _session_cookie(dashboard), path=_session_path(dashboard), httponly=True,
        secure=_has_secure_transport(request), samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"


@router.get("/me")
async def me(user=Depends(get_current_user)):
    return user
