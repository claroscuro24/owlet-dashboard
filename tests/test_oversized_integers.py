import pytest

from app.auth_store import AuthStore
from app.main import create_app
from app.store import ReadingStore
from tests.conftest import client_for, make_user
from tests.conftest import test_settings as _test_settings

# One past the largest integer SQLite can bind.
TOO_BIG = 2**63


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", f"/api/notifications?offset={TOO_BIG}"),
        ("get", f"/api/oxygen-challenges?offset={TOO_BIG}"),
        ("delete", f"/api/events/{TOO_BIG}"),
        ("delete", f"/api/oxygen-challenges/{TOO_BIG}"),
        ("post", f"/api/accounts/{TOO_BIG}/profiles/refresh"),
        ("get", f"/api/mini?account={TOO_BIG}"),
    ],
)
async def test_integers_beyond_sqlite_range_are_rejected_not_crashed(tmp_path, method, path):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    auth = AuthStore(store.db_path)
    _, session = await make_user(auth, "owner@example.test")
    app = create_app(store=store, settings=_test_settings(), start_poller=False, auth_store=auth)

    with client_for(app, session) as client:
        client.raise_server_exceptions = False
        response = getattr(client, method)(path)

    assert response.status_code == 422
