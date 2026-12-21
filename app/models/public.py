"""Explicit API views for identity documents that can also hold credentials."""

_WORKSPACE_FIELDS = (
    "name", "brand_name", "instagram_username", "business_information", "location",
    "delivery_information", "business_hours", "language", "tone", "automation_enabled",
    "llm_enabled", "rate_limit_per_minute", "monthly_llm_limit", "monthly_llm_token_limit",
    "monthly_data_limit_mb", "active", "created_at", "updated_at",
)

_USER_FIELDS = ("email", "client_id", "role", "active", "is_active", "created_at", "updated_at")


def public_workspace(document: dict) -> dict:
    return {"id": str(document["_id"]), **{key: document[key] for key in _WORKSPACE_FIELDS if key in document}}


def public_user(document: dict) -> dict:
    return {"id": str(document["_id"]), **{key: document[key] for key in _USER_FIELDS if key in document}}
