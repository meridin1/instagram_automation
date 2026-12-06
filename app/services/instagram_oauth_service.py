"""Instagram Business Login and long-lived token lifecycle helpers."""
from datetime import datetime, timedelta, timezone
import logging
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from fastapi import HTTPException

from app.core.config import settings
from app.database.mongo import db
from app.services.secret_service import account_access_token, encrypt_secret

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://www.instagram.com/oauth/authorize"
SHORT_TOKEN_URL = "https://api.instagram.com/oauth/access_token"
LONG_TOKEN_URL = "https://graph.instagram.com/access_token"
REFRESH_TOKEN_URL = "https://graph.instagram.com/refresh_access_token"
REQUIRED_PERMISSIONS = {"instagram_business_basic", "instagram_business_manage_messages"}


def oauth_is_configured() -> bool:
    return bool(
        settings.instagram_app_id.strip()
        and settings.instagram_app_secret.strip()
        and settings.instagram_webhook_verify_token.strip()
    )


def callback_url() -> str:
    configured = settings.instagram_oauth_redirect_uri.strip()
    if configured:
        return configured
    return settings.public_base_url.rstrip("/") + "/api/instagram/oauth/callback"


def webhook_url() -> str:
    return settings.public_base_url.rstrip("/") + "/webhooks/instagram"


def dashboard_origin() -> str:
    parts = urlsplit(settings.instagram_oauth_dashboard_url.strip())
    if parts.scheme not in {"https", "http"} or not parts.netloc:
        raise RuntimeError("INSTAGRAM_OAUTH_DASHBOARD_URL must be an absolute HTTP(S) URL")
    if settings.app_env.lower() == "production" and parts.scheme != "https":
        raise RuntimeError("INSTAGRAM_OAUTH_DASHBOARD_URL must use HTTPS in production")
    return f"{parts.scheme}://{parts.netloc}"


def build_authorization_url(state: str) -> str:
    if not oauth_is_configured():
        raise HTTPException(
            status_code=503,
            detail="Instagram Business Login is not configured on this server.",
        )

    embed_url = settings.instagram_login_embed_url.strip()
    if embed_url:
        parts = urlsplit(embed_url)
        if parts.scheme != "https" or parts.netloc.lower() not in {
            "instagram.com", "www.instagram.com"
        } or parts.path.rstrip("/") != "/oauth/authorize":
            raise RuntimeError("INSTAGRAM_LOGIN_EMBED_URL must be Meta's Instagram OAuth authorize URL")
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        if query.get("client_id") != settings.instagram_app_id:
            raise RuntimeError("Instagram Login embed URL client_id does not match INSTAGRAM_APP_ID")
        if query.get("redirect_uri") != callback_url():
            raise RuntimeError("Instagram Login embed URL redirect_uri does not match the configured callback URL")
        if query.get("response_type") != "code":
            raise RuntimeError("Instagram Login embed URL must use response_type=code")
        scopes = set(query.get("scope", "").replace(" ", ",").split(","))
        if not REQUIRED_PERMISSIONS.issubset(scopes):
            raise RuntimeError("Instagram Login embed URL must request Instagram basic and messaging permissions")
        query["state"] = state
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))

    query = {
        "client_id": settings.instagram_app_id,
        "redirect_uri": callback_url(),
        "response_type": "code",
        "scope": ",".join(sorted(REQUIRED_PERMISSIONS)),
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(query)}"


def _first_data_object(payload: dict) -> dict:
    data = payload.get("data")
    if isinstance(data, list):
        return data[0] if data and isinstance(data[0], dict) else {}
    return payload


def _permissions(value) -> set[str]:
    if isinstance(value, str):
        return {part.strip() for part in value.replace(" ", ",").split(",") if part.strip()}
    if isinstance(value, list):
        return {str(part).strip() for part in value if str(part).strip()}
    return set()


def _log_oauth_rejection(response: httpx.Response, operation: str) -> None:
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    error = payload.get("error")
    if not isinstance(error, dict):
        error = payload

    # Meta sometimes echoes request data. Log only numeric codes and fixed labels.
    code = error.get("code")
    subcode = error.get("error_subcode")
    message = error.get("message") or error.get("error_message")
    message = message.casefold() if isinstance(message, str) else ""
    reason = "unclassified"
    for phrase, label in (
        ("client secret", "client_secret"),
        ("client_secret", "client_secret"),
        ("grant type", "grant_type"),
        ("grant_type", "grant_type"),
        ("redirect_uri", "redirect_uri"),
        ("permission", "permissions"),
        ("expired", "expired"),
        ("access token", "access_token"),
    ):
        if phrase in message:
            reason = label
            break
    logger.warning(
        "Instagram OAuth request failed: operation=%s status=%s meta_code=%s meta_subcode=%s reason=%s",
        operation,
        response.status_code,
        code if type(code) is int else None,
        subcode if type(subcode) is int else None,
        reason,
    )


async def _request_json(client: httpx.AsyncClient, method: str, url: str, operation: str, **kwargs) -> dict:
    try:
        response = await client.request(method, url, **kwargs)
    except httpx.RequestError:
        logger.warning("Instagram OAuth network error: operation=%s", operation)
        raise HTTPException(502, f"Could not connect to Instagram during {operation}.") from None

    if response.is_error:
        _log_oauth_rejection(response, operation)
        raise HTTPException(502, f"Instagram {operation} failed (HTTP {response.status_code}).")

    try:
        result = response.json()
    except ValueError as exc:
        raise HTTPException(502, f"Instagram returned invalid JSON during {operation}.") from exc
    if not isinstance(result, dict) or result.get("error"):
        _log_oauth_rejection(response, operation)
        raise HTTPException(502, f"Instagram rejected the {operation} request.")
    return result


async def exchange_authorization_code(code: str) -> dict:
    """Exchange the one-time code, extend its token, and load the IG profile."""
    code = str(code or "").strip()
    if not code or not oauth_is_configured():
        raise HTTPException(400 if not code else 503, "Instagram authorization could not be completed.")

    async with httpx.AsyncClient(timeout=20.0) as client:
        short_response = await _request_json(
            client,
            "POST",
            SHORT_TOKEN_URL,
            "authorization-code exchange",
            data={
                "client_id": settings.instagram_app_id,
                "client_secret": settings.instagram_app_secret,
                "grant_type": "authorization_code",
                "redirect_uri": callback_url(),
                "code": code,
            },
        )
        short_token_data = _first_data_object(short_response)
        short_token = str(short_token_data.get("access_token") or "").strip()
        granted = _permissions(short_token_data.get("permissions"))
        missing = REQUIRED_PERMISSIONS - granted
        if not short_token or missing:
            logger.warning(
                "Instagram OAuth did not grant required permissions: missing=%s",
                ",".join(sorted(missing)),
            )
            raise HTTPException(
                403,
                "Instagram did not grant the required account and messaging permissions. Please reconnect and approve both permissions.",
            )

        long_response = await _request_json(
            client,
            "GET",
            LONG_TOKEN_URL,
            "long-lived token exchange",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": settings.instagram_app_secret,
                "access_token": short_token,
            },
        )
        access_token = str(long_response.get("access_token") or "").strip()
        expires_in = int(long_response.get("expires_in") or 0)
        if not access_token or expires_in <= 0:
            raise HTTPException(502, "Instagram did not return a valid long-lived access token.")

        profile_response = await _request_json(
            client,
            "GET",
            f"https://graph.instagram.com/{settings.instagram_graph_version.strip('/')}/me",
            "professional-account lookup",
            params={
                "fields": "user_id,username,account_type",
                "access_token": access_token,
            },
        )

    profile = _first_data_object(profile_response)
    user_id = str(profile.get("user_id") or profile.get("id") or "").strip()
    username = str(profile.get("username") or "").strip().lstrip("@")
    if not user_id or not username:
        raise HTTPException(502, "Instagram did not return the connected professional account profile.")

    account_type = str(profile.get("account_type") or "").lower()
    if account_type and account_type not in {"business", "media_creator", "creator"}:
        raise HTTPException(422, "Only Instagram Business and Creator accounts can be connected.")

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    return {
        "instagram_user_id": user_id,
        "username": username,
        "access_token": access_token,
        "token_expires_at": expires_at,
        "permissions": sorted(granted),
        "account_type": account_type or None,
    }


async def current_instagram_token(account: dict) -> str:
    """Refresh embedded-login tokens shortly before expiry and persist rotation."""
    token = account_access_token(account)
    expiry = account.get("token_expires_at")
    if not expiry:
        # Existing manually connected accounts may not store an expiry.
        return token
    if isinstance(expiry, str):
        try:
            expiry = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
        except ValueError:
            logger.warning("Stored Instagram token expiry is invalid; leaving token unchanged")
            return token
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    if expiry > now + timedelta(days=14):
        return token

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await _request_json(
                client,
                "GET",
                REFRESH_TOKEN_URL,
                "token refresh",
                params={"grant_type": "ig_refresh_token", "access_token": token},
            )
    except HTTPException:
        if expiry <= now:
            raise
        logger.warning("Instagram token refresh failed before expiry; continuing with current token")
        return token

    refreshed = str(response.get("access_token") or "").strip()
    expires_in = int(response.get("expires_in") or 0)
    if not refreshed or expires_in <= 0:
        if expiry <= now:
            raise HTTPException(502, "Instagram access token expired and could not be refreshed.")
        return token

    new_expiry = now + timedelta(seconds=expires_in)
    account["access_token_encrypted"] = encrypt_secret(refreshed)
    account["token_expires_at"] = new_expiry
    await db().instagram_accounts.update_one(
        {"_id": account["_id"], "client_id": account["client_id"]},
        {"$set": {
            "access_token_encrypted": account["access_token_encrypted"],
            "token_expires_at": new_expiry,
            "updated_at": now,
        }},
    )
    return refreshed
