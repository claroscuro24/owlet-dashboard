import time

import aiohttp
import pytest
from fastapi.testclient import TestClient
from pyowletapi.exceptions import (
    OwletAuthenticationError,
    OwletConnectionError,
    OwletCredentialsError,
)

import app.main as main_module
from app.auth_store import AuthStore
from app.main import create_app
from app.store import ReadingStore
from tests.conftest import make_user
from tests.conftest import test_settings as make_settings


class _FakePoller:
    def start(self):
        pass

    async def stop(self):
        pass


class _FakeClient:
    async def close(self):
        pass


async def _linked_account(tmp_path):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    auth = AuthStore(store.db_path)
    await store.init()
    user, _session = await make_user(auth, "parent@example.test")
    account = await store.create_account(
        email="sock@example.test",
        user_id=user["id"],
        api_token="api-token",
        api_token_expiry=9999999999.0,
        refresh_token="valid-refresh-token",
        status="active",
    )
    return store, auth, account


def _boot(store, auth, monkeypatch, factory):
    monkeypatch.setattr(main_module, "create_account_poller", factory)
    app = create_app(store=store, settings=make_settings(history_backfill=False), auth_store=auth)
    with TestClient(app) as client:
        return client.get("/api/health").json()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        aiohttp.ClientConnectionError("Temporary failure in name resolution"),
        TimeoutError(),
        OwletConnectionError("Error sending request"),
        OwletAuthenticationError("Too many incorrect attempts"),
        # pyowletapi reports an Owlet outage with its authentication error type.
        OwletAuthenticationError("Generic error contact dev, 503"),
        OwletAuthenticationError("Generic ayla endpoint error, contact dev"),
        OwletAuthenticationError(),
    ],
)
async def test_booting_without_network_does_not_disable_the_account(tmp_path, monkeypatch, failure):
    store, auth, account = await _linked_account(tmp_path)

    async def offline(**_kwargs):
        raise failure

    _boot(store, auth, monkeypatch, offline)
    assert (await store.get_account(account["id"]))["status"] == "active"

    started = []

    async def online(*, store, account, **_kwargs):
        started.append(account["id"])
        return _FakePoller(), _FakeClient()

    health = _boot(store, auth, monkeypatch, online)
    assert started == [account["id"]]
    assert health["collecting"] is True


@pytest.mark.asyncio
async def test_collection_resumes_on_its_own_once_the_network_is_back(tmp_path, monkeypatch):
    store, auth, account = await _linked_account(tmp_path)
    attempts = []

    async def back_on_the_third_try(*, store, account, **_kwargs):
        attempts.append(account["id"])
        if len(attempts) < 3:
            raise aiohttp.ClientConnectionError("Temporary failure in name resolution")
        return _FakePoller(), _FakeClient()

    monkeypatch.setattr(main_module, "create_account_poller", back_on_the_third_try)
    monkeypatch.setattr(main_module, "START_RETRY_SECONDS", 0.01)
    monkeypatch.setattr(main_module, "START_RETRY_MAX_SECONDS", 0.02)
    app = create_app(store=store, settings=make_settings(history_backfill=False), auth_store=auth)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["collecting"] is False
        deadline = time.monotonic() + 5
        while not client.get("/api/health").json()["collecting"] and time.monotonic() < deadline:
            time.sleep(0.02)
        assert client.get("/api/health").json()["collecting"] is True
        time.sleep(0.1)   # and it stops trying once it is collecting

    assert attempts == [account["id"]] * 3
    assert (await store.get_account(account["id"]))["status"] == "active"


@pytest.mark.asyncio
async def test_a_login_rejected_on_a_later_try_stops_the_retries(tmp_path, monkeypatch):
    store, auth, account = await _linked_account(tmp_path)
    attempts = []

    async def offline_then_rejected(**_kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise TimeoutError()
        raise OwletAuthenticationError("Refresh token not valid")

    monkeypatch.setattr(main_module, "create_account_poller", offline_then_rejected)
    monkeypatch.setattr(main_module, "START_RETRY_SECONDS", 0.01)
    app = create_app(store=store, settings=make_settings(history_backfill=False), auth_store=auth)
    with TestClient(app) as client:
        deadline = time.monotonic() + 5
        while len(attempts) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        time.sleep(0.1)
        assert client.get("/api/health").json()["collecting"] is False

    assert len(attempts) == 2
    assert (await store.get_account(account["id"]))["status"] == "needs_reauth"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "refusal",
    [
        OwletAuthenticationError("Refresh token not valid"),
        OwletAuthenticationError("No refresh token supplied"),
        OwletCredentialsError("Invalid login credentials"),
    ],
)
async def test_a_rejected_login_still_asks_to_sign_in_again(tmp_path, monkeypatch, refusal):
    store, auth, account = await _linked_account(tmp_path)

    async def rejected(**_kwargs):
        raise refusal

    _boot(store, auth, monkeypatch, rejected)
    assert (await store.get_account(account["id"]))["status"] == "needs_reauth"
