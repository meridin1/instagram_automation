from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api.routes import clients
from app.models.schemas import AutomationSettingsUpdate


@pytest.fixture
def database(monkeypatch):
    store = SimpleNamespace(
        automation_settings=AsyncMock(),
        clients=AsyncMock(),
    )
    monkeypatch.setattr(clients, "db", lambda: store)
    return store


@pytest.mark.asyncio
async def test_llm_toggle_preserves_unrelated_automation_settings(monkeypatch, database):
    monkeypatch.setattr(clients.settings, "llm_enabled", True)
    monkeypatch.setattr(clients.settings, "llm_api_key", "test-provider-key")

    await clients.update_automation_settings(
        AutomationSettingsUpdate(llm_enabled=True), "507f1f77bcf86cd799439011"
    )

    update = database.automation_settings.update_one.await_args.args[1]["$set"]
    assert set(update) == {"llm_enabled", "updated_at"}
    assert update["llm_enabled"] is True
    assert database.clients.update_one.await_args.args[1]["$set"] == update


@pytest.mark.asyncio
@pytest.mark.parametrize(("enabled", "key"), [(False, "test-provider-key"), (True, " ")])
async def test_llm_provider_unavailable_is_reported_without_changing_preference(monkeypatch, database, enabled, key):
    monkeypatch.setattr(clients.settings, "llm_enabled", enabled)
    monkeypatch.setattr(clients.settings, "llm_api_key", key)
    database.automation_settings.find_one.return_value = {"llm_enabled": False}
    client_id = "507f1f77bcf86cd799439011"

    assert await clients.get_automation_settings(client_id) == {
        "llm_history_mode": "recent", "llm_enabled": False, "llm_available": False,
        "low_confidence_threshold": clients.settings.tier1_confidence_threshold,
    }
    with pytest.raises(HTTPException) as error:
        await clients.update_automation_settings(AutomationSettingsUpdate(llm_enabled=True), client_id)

    assert error.value.status_code == 409
    database.automation_settings.update_one.assert_not_awaited()
    database.clients.update_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_history_mode_updates_only_the_current_store(database):
    store_id = "507f1f77bcf86cd799439011"
    await clients.update_automation_settings(AutomationSettingsUpdate(llm_history_mode="full"), store_id)

    args = database.automation_settings.update_one.await_args.args
    assert args[0] == {"client_id": store_id}
    assert args[1]["$set"]["llm_history_mode"] == "full"
    assert "llm_enabled" not in args[1]["$set"]
    assert "llm_history_mode" not in database.clients.update_one.await_args.args[1]["$set"]
