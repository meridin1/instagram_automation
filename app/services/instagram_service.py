
import hashlib
import hmac
import logging
import re
from typing import Any

import httpx
from fastapi import HTTPException

logger = logging.getLogger(__name__)

GRAPH_ORIGINS = frozenset({"https://graph.instagram.com", "https://graph.facebook.com"})
GRAPH_VERSION = re.compile(r"v[0-9]{1,3}\.[0-9]{1,3}")


def valid_graph_endpoint(base: str, version: str) -> bool:
    return base in GRAPH_ORIGINS and GRAPH_VERSION.fullmatch(version) is not None


class InstagramService:
    """Instagram Graph API operations for Meridin."""

    DEFAULT_TIMEOUT = 20.0

    async def get_sender_username(self, sender_id: str, access_token: str, config: dict) -> str | None:
        """Read the username for an Instagram-scoped messaging sender."""
        base = str(config.get("graph_base_url") or "").rstrip("/")
        version = str(config.get("graph_version") or "")
        if not valid_graph_endpoint(base, version) or not re.fullmatch(r"[0-9]+", sender_id):
            return None

        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.get(
                    self._url(sender_id, config),
                    params={"fields": "username"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            response.raise_for_status()
            profile = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        username = profile.get("username") if isinstance(profile, dict) else None
        return username if isinstance(username, str) and re.fullmatch(r"[A-Za-z0-9._]{1,30}", username) else None

    def _url(self, path: str, config: dict) -> str:
        """Build a URL using the configured Graph API base and version."""
        base = str(config.get("graph_base_url") or "").rstrip("/")
        version = str(config.get("graph_version") or "")

        if not valid_graph_endpoint(base, version):
            raise HTTPException(
                status_code=503,
                detail="Instagram Graph API configuration is invalid.",
            )

        return f"{base}/{version}/{path.lstrip('/')}"

    @staticmethod
    def _validate_config(config: dict | None) -> dict:
        config = config or {}

        if not config.get("graph_base_url") or not config.get("graph_version"):
            raise HTTPException(
                status_code=503,
                detail="Instagram Graph API configuration is missing.",
            )

        return config

    @staticmethod
    def _read_json(response: httpx.Response, operation: str) -> dict[str, Any]:
        """Validate an API response and return its JSON object."""
        if response.is_error:
            logger.warning(
                "Instagram API request failed: operation=%s status=%s",
                operation, response.status_code,
            )
            raise HTTPException(
                status_code=502,
                detail={"message": f"Instagram {operation} failed.",
                        "instagram_status": response.status_code},
            )

        try:
            result = response.json()
        except ValueError as exc:
            logger.error(
                "Instagram API returned invalid JSON: operation=%s status=%s",
                operation,
                response.status_code,
            )
            raise HTTPException(
                status_code=502,
                detail="Instagram returned an invalid API response.",
            ) from exc

        if not isinstance(result, dict):
            raise HTTPException(
                status_code=502,
                detail="Instagram returned an unexpected API response.",
            )

        return result

    async def verify_manual_account(self, expected_id: str, token: str, config: dict) -> str:
        """Return the verified username only when the token belongs to the supplied account."""
        facebook = str(config.get("graph_base_url", "")).rstrip("/") == "https://graph.facebook.com"
        fields = "instagram_business_account{id,username}" if facebook else "user_id,username,account_type"
        try:
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
                response = await client.get(self._url("me", config), params={"fields": fields},
                                            headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError:
            raise HTTPException(502, "Could not verify the Instagram account with Meta.") from None
        if response.status_code in {400, 401, 403}:
            raise HTTPException(422, "Meta could not verify the supplied Instagram token.")
        profile = self._read_json(response, "account verification")
        if facebook:
            profile = profile.get("instagram_business_account")
        if not isinstance(profile, dict):
            raise HTTPException(422, "The token must belong to an Instagram professional account.")
        account_id = str(profile.get("user_id") or profile.get("id") or "")
        username = str(profile.get("username") or "")
        kind = str(profile.get("account_type") or "").casefold()
        if (account_id != expected_id or not re.fullmatch(r"[A-Za-z0-9._]{1,30}", username)
                or (kind and kind not in {"business", "media_creator", "creator"})):
            raise HTTPException(422, "The token does not match the supplied Instagram professional account.")
        return username

    async def subscribe_messages(
        self,
        ig_user_id: str,
        access_token: str,
        config: dict | None = None,
    ) -> dict[str, Any]:
        """
        Subscribe the connected Instagram account to messaging webhooks.

        This uses /me/subscribed_apps for the configured Instagram Login
        integration. ig_user_id remains in the method signature for
        compatibility with existing route callers.
        """
        config = self._validate_config(config)

        if not access_token:
            raise HTTPException(
                status_code=401,
                detail="Instagram account access token is missing.",
            )

        url = self._url("me/subscribed_apps", config)
        fields = "messages,messaging_postbacks"

        logger.info(
            "Instagram subscription requested: account_id=%s fields=%s",
            ig_user_id,
            fields,
        )

        try:
            async with httpx.AsyncClient(
                timeout=self.DEFAULT_TIMEOUT
            ) as client:
                response = await client.post(
                    url,
                    data={
                        "subscribed_fields": fields,
                        "access_token": access_token,
                    },
                )

            result = self._read_json(response, "webhook subscription")

            logger.info(
                "Instagram subscription API succeeded: account_id=%s "
                "http_status=%s",
                ig_user_id,
                response.status_code,
            )

            return result

        except httpx.TimeoutException as exc:
            logger.warning(
                "Instagram subscription request timed out: account_id=%s",
                ig_user_id,
            )
            raise HTTPException(
                status_code=504,
                detail="Instagram subscription request timed out.",
            ) from exc

        except httpx.RequestError as exc:
            logger.warning(
                "Instagram subscription network error: account_id=%s",
                ig_user_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Could not connect to the Instagram API.",
            ) from exc

    async def get_subscribed_apps(
        self,
        access_token: str,
        config: dict | None = None,
    ) -> dict[str, Any]:
        """
        Attempt to inspect the connected account's subscribed apps.

        Confirm this GET operation is supported by the Graph API product and
        version configured for your app. It does not change any subscriptions.
        """
        config = self._validate_config(config)

        if not access_token:
            raise HTTPException(
                status_code=401,
                detail="Instagram account access token is missing.",
            )

        url = self._url("me/subscribed_apps", config)

        try:
            async with httpx.AsyncClient(
                timeout=self.DEFAULT_TIMEOUT
            ) as client:
                response = await client.get(
                    url,
                    headers={"Authorization": f"Bearer {access_token}"},
                )

            result = self._read_json(response, "subscription inspection")

            logger.info(
                "Instagram subscription inspection succeeded: http_status=%s",
                response.status_code,
            )

            return result

        except httpx.TimeoutException as exc:
            logger.warning("Instagram subscription inspection timed out")
            raise HTTPException(
                status_code=504,
                detail="Instagram subscription inspection timed out.",
            ) from exc

        except httpx.RequestError as exc:
            logger.warning(
                "Instagram subscription inspection network error"
            )
            raise HTTPException(
                status_code=502,
                detail="Could not connect to the Instagram API.",
            ) from exc

    async def send_text(
        self,
        ig_user_id: str,
        access_token: str,
        recipient_id: str,
        text: str,
        config: dict | None = None,
    ) -> dict[str, Any]:
        """Send a text DM through the configured Instagram Graph API."""
        config = self._validate_config(config)

        if not access_token:
            raise HTTPException(
                status_code=401,
                detail="Instagram account access token is missing.",
            )

        if not ig_user_id or not recipient_id:
            raise HTTPException(
                status_code=400,
                detail="Instagram account ID and recipient ID are required.",
            )

        if not text or not text.strip():
            raise HTTPException(
                status_code=400,
                detail="Message text cannot be empty.",
            )

        url = self._url(f"{ig_user_id}/messages", config)

        payload = {
            "recipient": {"id": recipient_id},
            "message": {"text": text.strip()},
        }

        headers = {
            "Authorization": f"Bearer {access_token}",
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers=headers,
                )

            result = self._read_json(response, "message sending")

            logger.info(
                "Instagram message API succeeded: account_id=%s "
                "http_status=%s",
                ig_user_id,
                response.status_code,
            )

            return result

        except httpx.TimeoutException as exc:
            logger.warning(
                "Instagram message request timed out: account_id=%s",
                ig_user_id,
            )
            raise HTTPException(
                status_code=504,
                detail="Instagram message request timed out.",
            ) from exc

        except httpx.RequestError as exc:
            logger.warning(
                "Instagram message network error: account_id=%s",
                ig_user_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Could not connect to the Instagram API.",
            ) from exc

    async def send_image(
        self,
        ig_user_id: str,
        access_token: str,
        recipient_id: str,
        image_url: str,
        config: dict | None = None,
    ) -> dict[str, Any]:
        """Send a publicly accessible product image as an Instagram DM attachment."""
        config = self._validate_config(config)
        if not access_token:
            raise HTTPException(status_code=401, detail="Instagram account access token is missing.")
        if not ig_user_id or not recipient_id:
            raise HTTPException(status_code=400, detail="Instagram account ID and recipient ID are required.")
        image_url = str(image_url or "").strip()
        if not image_url.startswith(("https://", "http://")):
            raise HTTPException(status_code=400, detail="A public HTTP(S) image URL is required.")

        url = self._url(f"{ig_user_id}/messages", config)
        payload = {
            "recipient": {"id": recipient_id},
            "message": {
                "attachment": {
                    "type": "image",
                    "payload": {"url": image_url, "is_reusable": True},
                }
            },
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    url, json=payload, headers={"Authorization": f"Bearer {access_token}"}
                )
            result = self._read_json(response, "image sending")
            logger.info("Instagram image send succeeded: account_id=%s http_status=%s", ig_user_id, response.status_code)
            return result
        except httpx.TimeoutException as exc:
            logger.warning("Instagram image request timed out: account_id=%s", ig_user_id)
            raise HTTPException(status_code=504, detail="Instagram image request timed out.") from exc
        except httpx.RequestError as exc:
            logger.warning("Instagram image network error: account_id=%s", ig_user_id)
            raise HTTPException(status_code=502, detail="Could not connect to the Instagram API.") from exc

    @staticmethod
    def verify_signature(
        raw_body: bytes,
        signature: str | None,
        app_secret: str | None = None,
    ) -> bool:
        """
        Verify Meta's X-Hub-Signature-256 header.

        Always pass the exact raw request body and the correct platform
        App Secret. Do not parse and re-serialize the JSON before verification.
        """
        if not app_secret or not signature:
            return False

        if not signature.startswith("sha256="):
            return False

        supplied_digest = signature[len("sha256="):].strip()

        if len(supplied_digest) != 64:
            return False

        try:
            bytes.fromhex(supplied_digest)
        except ValueError:
            return False

        expected_digest = hmac.new(
            app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()

        return hmac.compare_digest(
            supplied_digest.lower(),
            expected_digest,
        )
