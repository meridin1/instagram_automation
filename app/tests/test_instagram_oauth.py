import httpx
import pytest
from fastapi import HTTPException

from app.services import instagram_oauth_service as oauth


def configure_oauth(monkeypatch):
    monkeypatch.setattr(oauth.settings, "instagram_app_id", "123456789")
    monkeypatch.setattr(oauth.settings, "instagram_app_secret", "test-secret")
    monkeypatch.setattr(oauth.settings, "instagram_webhook_verify_token", "strong-verify-token")
    monkeypatch.setattr(oauth.settings, "instagram_oauth_redirect_uri", "https://api.example.com/api/instagram/oauth/callback")
    monkeypatch.setattr(oauth.settings, "instagram_login_embed_url", "")
    monkeypatch.setattr(oauth.settings, "instagram_graph_version", "v24.0")


def test_build_authorization_url_has_required_scopes_and_state(monkeypatch):
    configure_oauth(monkeypatch)
    url = oauth.build_authorization_url("one-time-state")
    assert url.startswith("https://www.instagram.com/oauth/authorize?")
    assert "state=one-time-state" in url
    assert "instagram_business_basic" in url
    assert "instagram_business_manage_messages" in url
    assert "redirect_uri=https%3A%2F%2Fapi.example.com%2Fapi%2Finstagram%2Foauth%2Fcallback" in url


def test_embed_url_is_validated_before_state_is_used(monkeypatch):
    configure_oauth(monkeypatch)
    monkeypatch.setattr(
        oauth.settings,
        "instagram_login_embed_url",
        "https://www.instagram.com/oauth/authorize?client_id=wrong&response_type=code",
    )
    with pytest.raises(RuntimeError, match="client_id"):
        oauth.build_authorization_url("state")


@pytest.mark.asyncio
async def test_code_exchange_extends_token_and_loads_account(monkeypatch):
    configure_oauth(monkeypatch)
    calls = []

    async def handler(request):
        calls.append(request)
        if request.url.host == "api.instagram.com":
            return httpx.Response(200, json={"data": [{
                "access_token": "short-token",
                "user_id": "app-scoped-id",
                "permissions": "instagram_business_basic,instagram_business_manage_messages",
            }]})
        if request.url.path.endswith("/access_token"):
            return httpx.Response(200, json={
                "access_token": "long-token",
                "expires_in": 5183944,
                "token_type": "bearer",
            })
        if request.url.path.endswith("/me"):
            return httpx.Response(200, json={
                "user_id": "ig-professional-id",
                "username": "meridin_shop",
                "account_type": "Business",
            })
        return httpx.Response(404, json={"error": "unexpected request"})

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        return original_client(*args, transport=transport, **kwargs)

    monkeypatch.setattr(oauth.httpx, "AsyncClient", mock_client)
    connected = await oauth.exchange_authorization_code("one-use-code")

    assert connected["instagram_user_id"] == "ig-professional-id"
    assert connected["username"] == "meridin_shop"
    assert connected["access_token"] == "long-token"
    assert connected["token_expires_at"] is not None
    assert len(calls) == 3
    long_token_request = calls[1]
    assert long_token_request.method == "GET"
    assert long_token_request.url.host == "graph.instagram.com"
    assert long_token_request.url.path == "/access_token"
    assert long_token_request.url.params["grant_type"] == "ig_exchange_token"
    assert long_token_request.url.params["access_token"] == "short-token"
    assert "client_secret=test-secret" not in str(calls[-1].url)


@pytest.mark.asyncio
async def test_code_exchange_rejects_missing_messaging_permission(monkeypatch):
    configure_oauth(monkeypatch)

    async def handler(request):
        return httpx.Response(200, json={"data": [{
            "access_token": "short-token",
            "permissions": "instagram_business_basic",
        }]})

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient
    monkeypatch.setattr(
        oauth.httpx,
        "AsyncClient",
        lambda *args, **kwargs: original_client(*args, transport=transport, **kwargs),
    )
    with pytest.raises(HTTPException) as error:
        await oauth.exchange_authorization_code("one-use-code")
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_legacy_token_without_expiry_is_preserved():
    assert await oauth.current_instagram_token({"access_token": "legacy-token"}) == "legacy-token"


from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from starlette.requests import Request
from app.api.routes import instagram as instagram_routes


class FakeCollection:
    def __init__(self):
        self.items = []

    async def insert_one(self, document):
        self.items.append(dict(document))

    async def find_one_and_delete(self, query):
        for index, document in enumerate(self.items):
            if document.get("state_hash") == query.get("state_hash") and document.get("expires_at") > query["expires_at"]["$gt"]:
                return self.items.pop(index)
        return None

    async def find_one(self, query):
        def matches(item, condition):
            for key, value in condition.items():
                if key == "$or":
                    if not any(matches(item, alternative) for alternative in value):
                        return False
                elif item.get(key) != value:
                    return False
            return True
        return next((item for item in self.items if matches(item, query)), None)

    async def update_one(self, query, update, upsert=False):
        item = await self.find_one(query)
        if item is None:
            item = {"_id": "account-record"}
            self.items.append(item)
        item.update(update.get("$set", {}))


class FakeDatabase:
    def __init__(self):
        self.instagram_oauth_states = FakeCollection()
        self.instagram_accounts = FakeCollection()


def request_for_query(query):
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": "/api/instagram/oauth/callback",
        "raw_path": b"/api/instagram/oauth/callback",
        "query_string": query.encode(),
        "headers": [],
        "server": ("api.example.com", 443),
        "client": ("127.0.0.1", 1),
    }
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}
    return Request(scope, receive)


@pytest.mark.asyncio
async def test_oauth_state_is_one_use_and_account_is_saved(monkeypatch):
    configure_oauth(monkeypatch)
    fake_db = FakeDatabase()
    monkeypatch.setattr(instagram_routes, "db", lambda: fake_db)
    monkeypatch.setattr(instagram_routes, "exchange_authorization_code", lambda code: None)

    async def exchange(code):
        assert code == "single-use-code"
        return {
            "instagram_user_id": "ig-42",
            "username": "meridin_test",
            "access_token": "long-lived-token",
            "token_expires_at": datetime.now(timezone.utc) + timedelta(days=59),
            "account_type": "business",
        }

    class FakeInstagramService:
        async def subscribe_messages(self, *args):
            return {"success": True}

    async def get_config(client_id):
        return {"graph_base_url": "https://graph.instagram.com", "graph_version": "v24.0"}

    monkeypatch.setattr(instagram_routes, "exchange_authorization_code", exchange)
    monkeypatch.setattr(instagram_routes, "InstagramService", FakeInstagramService)
    monkeypatch.setattr(instagram_routes, "get_client_meta_config", get_config)
    monkeypatch.setattr(instagram_routes, "encrypt_secret", lambda token: "encrypted:" + token)

    start = await instagram_routes.start_instagram_oauth("client-1")
    query = parse_qs(urlsplit(start["authorization_url"]).query)
    state = query["state"][0]
    assert len(fake_db.instagram_oauth_states.items) == 1

    response = await instagram_routes.instagram_oauth_callback(
        request_for_query(f"state={state}&code=single-use-code")
    )
    assert response.status_code == 200
    assert b'"status":"connected"' in response.body
    saved = await fake_db.instagram_accounts.find_one({"instagram_user_id": "ig-42"})
    assert saved["client_id"] == "client-1"
    assert saved["access_token_encrypted"] == "encrypted:long-lived-token"
    assert saved["webhook_subscribed"] is True

    replay = await instagram_routes.instagram_oauth_callback(
        request_for_query(f"state={state}&code=single-use-code")
    )
    assert b'"status":"invalid_state"' in replay.body


@pytest.mark.asyncio
async def test_shared_webhook_validates_signature_and_dispatches_to_tenant(monkeypatch):
    configure_oauth(monkeypatch)
    monkeypatch.setattr(oauth.settings, "instagram_app_secret", "platform-secret")
    fake_db = FakeDatabase()
    fake_db.webhook_events = FakeCollection()
    await fake_db.instagram_accounts.insert_one({
        "instagram_user_id": "ig-business",
        "identity_verified": True,
        "client_id": "client-42",
        "active": True,
    })
    monkeypatch.setattr(instagram_routes, "db", lambda: fake_db)
    routed = []

    async def process(client_id, events):
        routed.append((client_id, events))
        return {"received": len(events), "processed": len(events), "skipped": 0, "errors": 0}

    monkeypatch.setattr(instagram_routes, "_process_webhook_events", process)
    body = (
        b'{"object":"instagram","entry":[{"id":"ig-business","messaging":['
        b'{"sender":{"id":"customer"},"recipient":{"id":"ig-business"},'
        b'"timestamp":1,"message":{"mid":"mid-1","text":"Hi"}}]}]}'
    )
    import hashlib
    import hmac
    signature = "sha256=" + hmac.new(b"platform-secret", body, hashlib.sha256).hexdigest()
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/webhooks/instagram",
        "raw_path": b"/webhooks/instagram",
        "query_string": b"",
        "headers": [(b"x-hub-signature-256", signature.encode())],
        "server": ("api.example.com", 443),
        "client": ("127.0.0.1", 1),
    }
    sent = False
    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.request", "body": b"", "more_body": False}

    result = await instagram_routes.receive_shared_instagram_webhook(Request(scope, receive))
    assert result["ok"] is True
    assert routed[0][0] == "client-42"
    assert routed[0][1][0]["message_id"] == "mid-1"


@pytest.mark.asyncio
async def test_token_exchange_logs_meta_codes_without_echoing_credentials(caplog):
    transport = httpx.MockTransport(lambda request: httpx.Response(
        400,
        json={"error": {
            "code": 190,
            "error_subcode": 463,
            "message": "The access token expired: sensitive-token",
        }},
    ))

    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(HTTPException) as exc:
            await oauth._request_json(
                client, "GET", oauth.LONG_TOKEN_URL, "long-lived token exchange"
            )

    assert exc.value.status_code == 502
    assert "status=400 meta_code=190 meta_subcode=463 reason=expired" in caplog.text
    assert "sensitive-token" not in caplog.text
    assert "sensitive-token" not in exc.value.detail
