import pytest
from fastapi.testclient import TestClient

from app.auth_store import AuthStore
from app.main import create_app
from app.models import normalize_reading
from app.store import ReadingStore
from tests.conftest import make_user
from tests.conftest import test_settings as make_settings

DASHBOARD_APIS = (
    "/api/summary?hours=24",
    "/api/insights?hours=24",
    "/api/widget?hours=24",
    "/api/oxygen-challenges?hours=24",
)


@pytest.fixture
async def signed_in(tmp_path):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    auth = AuthStore(store.db_path)
    await store.init()
    user, session = await make_user(auth, "parent@example.test")
    account = await store.create_account(email="sock@example.test", user_id=user["id"])
    for minute in range(0, 60, 5):
        await store.insert_reading(
            normalize_reading(
                {"heart_rate": 120, "oxygen_saturation": 97, "last_updated": f"2026-07-02T00:{minute:02d}:00Z"},
                "SOCK1",
            ),
            account_id=account["id"],
        )
    app = create_app(store=store, settings=make_settings(), start_poller=False, auth_store=auth)
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("owlet_session", session)
    return client


@pytest.mark.asyncio
async def test_malformed_challenge_time_is_rejected(signed_in):
    created = signed_in.post("/api/oxygen-challenges", json={"start_time": "yesterday 9pm"})
    assert created.status_code == 400

    challenge = signed_in.post("/api/oxygen-challenges", json={"start_time": "2026-07-02T00:10:00Z"}).json()
    patched = signed_in.patch(f"/api/oxygen-challenges/{challenge['id']}", json={"end_time": "later"})
    assert patched.status_code == 400


@pytest.mark.asyncio
async def test_challenge_time_without_an_offset_is_read_as_utc(signed_in):
    """What a script or an <input type="datetime-local"> naturally sends. It
    used to be stored as-is and then crash every endpoint that compares
    challenge windows with (timezone-aware) reading timestamps."""
    created = signed_in.post(
        "/api/oxygen-challenges",
        json={"start_time": "2026-07-02T00:10:00", "end_time": "2026-07-02T00:30:00"},
    )
    assert created.status_code == 200
    assert created.json()["start_time"] == "2026-07-02T00:10:00+00:00"
    assert created.json()["end_time"] == "2026-07-02T00:30:00+00:00"
    assert {path: signed_in.get(path).status_code for path in DASHBOARD_APIS} == dict.fromkeys(DASHBOARD_APIS, 200)


@pytest.mark.asyncio
async def test_a_challenge_already_stored_without_an_offset_no_longer_breaks_the_dashboard(signed_in, tmp_path):
    import sqlite3

    challenge = signed_in.post("/api/oxygen-challenges", json={"start_time": "2026-07-02T00:10:00Z"}).json()
    with sqlite3.connect(tmp_path / "owlet.sqlite3") as db:  # a row written before this fix
        db.execute(
            "UPDATE oxygen_challenges SET start_time = ?, end_time = ? WHERE id = ?",
            ("2026-07-02T00:10:00", "2026-07-02T00:30:00", challenge["id"]),
        )
    assert {path: signed_in.get(path).status_code for path in DASHBOARD_APIS} == dict.fromkeys(DASHBOARD_APIS, 200)
