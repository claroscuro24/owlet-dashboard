import asyncio
import threading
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
import app.poller as poller_module
from app.auth_store import AuthStore
from app.main import create_app
from app.owlet_client import OwletClient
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


class _RunningPoller(_FakePoller):
    started = []
    interval_seconds = 30

    def __init__(self, account_id, origin):
        self.account_id, self.origin, self.running = account_id, origin, False

    def start(self):
        self.running = True
        _RunningPoller.started.append(self)

    async def stop(self):
        self.running = False


class _LinkClient(_FakeClient):
    tokens = {"api_token": "new-api", "expiry": 9999999999.0, "refresh": "new-refresh"}

    def __init__(self, *_args, **_kwargs):
        pass

    async def connect(self):
        pass

    def discard_password(self):
        pass

    async def read_once(self):
        raise NotImplementedError


async def _act_while_waiting_for_the_network(tmp_path, monkeypatch, action, *, mid_attempt):
    """Boot offline, let the owner act while the start is being retried, then
    bring the network back. Returns the collectors left running."""
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    auth = AuthStore(store.db_path)
    await store.init()
    user, session = await make_user(auth, "parent@example.test")
    account = await store.create_account(
        email="sock@example.test", user_id=user["id"], api_token="api-token",
        api_token_expiry=9999999999.0, refresh_token="old-refresh", status="active",
    )
    online, attempts = threading.Event(), []

    async def factory(*, store, account, **_kwargs):
        attempts.append(account["id"])
        if len(attempts) == 1 or not mid_attempt and not online.is_set():
            raise aiohttp.ClientConnectionError("Temporary failure in name resolution")
        while not online.is_set():  # a login under way on a slow network
            await asyncio.sleep(0.01)
        await store.update_account_tokens(
            int(account["id"]), api_token="api-token", api_token_expiry=9999999999.0,
            refresh_token=account["refresh_token"], status="active",
        )
        return _RunningPoller(int(account["id"]), "retry"), _FakeClient()

    async def no_profiles(*_args, **_kwargs):
        return None

    _RunningPoller.started = []
    monkeypatch.setattr(main_module, "create_account_poller", factory)
    monkeypatch.setattr(main_module, "START_RETRY_SECONDS", 0.02)
    monkeypatch.setattr(main_module, "START_RETRY_MAX_SECONDS", 0.02)
    monkeypatch.setattr(main_module, "OwletClient", _LinkClient)
    monkeypatch.setattr(main_module, "Poller", lambda **kw: _RunningPoller(kw["account_id"], "link"))
    monkeypatch.setattr(main_module, "sync_profiles", no_profiles)
    app = create_app(store=store, settings=make_settings(history_backfill=False), auth_store=auth)
    with TestClient(app) as client:
        client.cookies.set("owlet_session", session)
        deadline = time.monotonic() + 5
        while len(attempts) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(attempts) >= 2
        assert action(client, account["id"]).status_code == 200
        online.set()
        time.sleep(0.2)
        running = [(p.account_id, p.origin) for p in _RunningPoller.started if p.running]
    assert not any(p.running for p in _RunningPoller.started)  # shutdown stops every collector
    return store, account["id"], running


@pytest.mark.asyncio
@pytest.mark.parametrize("mid_attempt", [False, True])
async def test_disconnecting_while_the_start_is_retried_stays_disconnected(tmp_path, monkeypatch, mid_attempt):
    store, account_id, running = await _act_while_waiting_for_the_network(
        tmp_path, monkeypatch, lambda c, i: c.post(f"/api/accounts/{i}/disconnect"), mid_attempt=mid_attempt
    )
    assert running == []
    account = await store.get_account(account_id)
    assert (account["status"], account["refresh_token"]) == ("disconnected", None)


@pytest.mark.asyncio
@pytest.mark.parametrize("mid_attempt", [False, True])
async def test_unlinking_while_the_start_is_retried_starts_no_collector(tmp_path, monkeypatch, mid_attempt):
    store, _account_id, running = await _act_while_waiting_for_the_network(
        tmp_path, monkeypatch, lambda c, i: c.delete(f"/api/accounts/{i}"), mid_attempt=mid_attempt
    )
    assert running == []
    assert await store.list_accounts() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("mid_attempt", [False, True])
async def test_relinking_while_the_start_is_retried_leaves_one_collector(tmp_path, monkeypatch, mid_attempt):
    store, account_id, running = await _act_while_waiting_for_the_network(
        tmp_path, monkeypatch,
        lambda c, _i: c.post("/api/accounts", json={"email": "sock@example.test", "password": "x"}),
        mid_attempt=mid_attempt,
    )
    assert running == [(account_id, "link")]
    assert (await store.get_account(account_id))["refresh_token"] == "new-refresh"


@pytest.mark.asyncio
async def test_a_failed_start_closes_its_connection(monkeypatch):
    made = []

    class Client(OwletClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            made.append(self)

        async def connect(self):
            raise aiohttp.ClientConnectionError("down")

    monkeypatch.setattr(poller_module, "OwletClient", Client)
    with pytest.raises(aiohttp.ClientConnectionError):
        await poller_module.create_account_poller(
            store=None, account={"id": 1, "api_token": "a", "refresh_token": "r"}, interval_seconds=30
        )
    assert made[0].api.session.closed


@pytest.mark.asyncio
async def test_a_first_start_from_env_credentials_is_retried_too(tmp_path, monkeypatch):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    auth = AuthStore(store.db_path)
    await store.init()
    attempts = []

    async def back_on_the_third_try(**kwargs):
        attempts.append(kwargs["account_id"])
        if len(attempts) < 3:
            raise aiohttp.ClientConnectionError("Temporary failure in name resolution")
        return _FakePoller(), _FakeClient()

    monkeypatch.setattr(main_module, "create_owlet_poller", back_on_the_third_try)
    monkeypatch.setattr(main_module, "START_RETRY_SECONDS", 0.01)
    monkeypatch.setattr(main_module, "START_RETRY_MAX_SECONDS", 0.02)
    settings = make_settings(
        history_backfill=False, OWLET_EMAIL="sock@example.test", OWLET_PASSWORD="synthetic-not-real"
    )
    app = create_app(store=store, settings=settings, auth_store=auth)
    with TestClient(app) as client:
        deadline = time.monotonic() + 5
        while not client.get("/api/health").json()["collecting"] and time.monotonic() < deadline:
            time.sleep(0.02)
        assert client.get("/api/health").json()["collecting"] is True
        time.sleep(0.1)

    assert len(attempts) == 3 and len(set(attempts)) == 1


@pytest.mark.asyncio
async def test_a_rejected_env_login_is_not_retried(tmp_path, monkeypatch):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    auth = AuthStore(store.db_path)
    await store.init()
    attempts = []

    async def refused(**kwargs):
        attempts.append(kwargs["account_id"])
        raise OwletCredentialsError("Invalid credentials")

    monkeypatch.setattr(main_module, "create_owlet_poller", refused)
    monkeypatch.setattr(main_module, "START_RETRY_SECONDS", 0.01)
    settings = make_settings(
        history_backfill=False, OWLET_EMAIL="sock@example.test", OWLET_PASSWORD="synthetic-not-real"
    )
    with TestClient(create_app(store=store, settings=settings, auth_store=auth)):
        time.sleep(0.1)
    assert len(attempts) == 1
