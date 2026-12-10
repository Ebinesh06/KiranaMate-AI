import asyncio

import httpx
import pytest

import database.db as db
import services.whatsapp_service as whatsapp_service


@pytest.fixture
def notification_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "kirana-test.db")
    for name in whatsapp_service._WHATSAPP_ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    with db.get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT UNIQUE
            );
            CREATE TABLE orders (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO customers (id, name, phone) VALUES ('C_TEST', 'Test Customer', '9000000001');
            INSERT INTO orders (id, customer_id, total, status)
            VALUES ('ORD-TEST-1', 'C_TEST', 152.50, 'CONFIRMED');
            """
        )
    db.ensure_whatsapp_schema()
    return db.DB_PATH


def _confirmation():
    return {
        "confirmed": True,
        "order": {
            "id": "ORD-TEST-1",
            "customer_id": "C_TEST",
            "total": 152.5,
            "status": "CONFIRMED",
        },
        "kiranacircle_rewards": {"customer_points_earned": 5},
    }


def _enable_real_config(monkeypatch, recipient="+15551234567"):
    monkeypatch.setenv("WHATSAPP_MODE", "real")
    monkeypatch.setenv("META_WHATSAPP_ACCESS_TOKEN", "test-token")
    monkeypatch.setenv("META_WHATSAPP_PHONE_NUMBER_ID", "123456789")
    monkeypatch.setenv("META_WHATSAPP_API_VERSION", "v21.0")
    monkeypatch.setenv("META_WHATSAPP_TEST_RECIPIENT", recipient)
    monkeypatch.setenv("META_WHATSAPP_TEMPLATE_NAME", "kirana_order_confirmation")
    monkeypatch.setenv("META_WHATSAPP_TEMPLATE_LANGUAGE", "en_US")


def _set_opt_in():
    with db.get_connection() as conn:
        conn.execute("UPDATE customers SET whatsapp_opt_in = 1 WHERE id = ?", ("C_TEST",))


def test_missing_credentials_simulates_once(notification_db):
    first = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))
    second = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))

    assert first == {"status": "simulated", "simulated": True}
    assert second["status"] == "simulated"
    assert second["duplicate"] is True
    with db.get_connection() as conn:
        row = conn.execute(
            "SELECT status, mode FROM whatsapp_notifications WHERE order_id = ?",
            ("ORD-TEST-1",),
        ).fetchone()
    assert tuple(row) == ("simulated", "simulated")


def test_real_send_requires_customer_opt_in(notification_db, monkeypatch):
    _enable_real_config(monkeypatch)
    request_count = 0

    async def fake_post(self, url, **kwargs):
        nonlocal request_count
        request_count += 1
        raise AssertionError("HTTP request must not be sent without opt-in")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))

    assert result["status"] == "skipped_opt_out"
    assert request_count == 0


def test_real_send_uses_meta_template_and_blocks_duplicate(notification_db, monkeypatch):
    _enable_real_config(monkeypatch)
    _set_opt_in()
    requests = []

    class Response:
        is_success = True

        @staticmethod
        def json():
            return {"messages": [{"id": "wamid.test"}]}

    async def fake_post(self, url, **kwargs):
        requests.append((url, kwargs))
        return Response()

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    first = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))
    second = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))

    assert first["status"] == "sent"
    assert first["simulated"] is False
    assert second["duplicate"] is True
    assert len(requests) == 1
    url, request = requests[0]
    assert url == "https://graph.facebook.com/v21.0/123456789/messages"
    assert request["json"]["to"] == "15551234567"
    assert request["json"]["template"]["components"][0]["parameters"] == [
        {"type": "text", "text": "Test Customer"},
        {"type": "text", "text": "ORD-TEST-1"},
        {"type": "text", "text": "152.50"},
        {"type": "text", "text": "5"},
    ]


def test_timeout_is_uncertain_and_never_retried(notification_db, monkeypatch):
    _enable_real_config(monkeypatch)
    _set_opt_in()
    request_count = 0

    async def fake_post(self, url, **kwargs):
        nonlocal request_count
        request_count += 1
        raise httpx.ReadTimeout("test timeout")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    first = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))
    second = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))

    assert first["status"] == "uncertain"
    assert second["status"] == "uncertain"
    assert second["duplicate"] is True
    assert request_count == 1
    with db.get_connection() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM whatsapp_notifications WHERE order_id = ?",
            ("ORD-TEST-1",),
        ).fetchone()
    assert tuple(row) == ("uncertain", "timeout")


def test_concurrent_notifications_only_make_one_request(notification_db, monkeypatch):
    _enable_real_config(monkeypatch)
    _set_opt_in()
    request_count = 0

    class Response:
        is_success = True

        @staticmethod
        def json():
            return {"messages": [{"id": "wamid.concurrent"}]}

    async def fake_post(self, url, **kwargs):
        nonlocal request_count
        request_count += 1
        await asyncio.sleep(0.02)
        return Response()

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    async def notify_twice():
        return await asyncio.gather(
            whatsapp_service.notify_confirmed_order(_confirmation()),
            whatsapp_service.notify_confirmed_order(_confirmation()),
        )

    results = asyncio.run(notify_twice())

    assert request_count == 1
    assert sum(result["status"] == "sent" for result in results) == 1
    assert sum(bool(result.get("duplicate")) for result in results) == 1


def test_verified_test_recipient_cannot_match_customer_phone(notification_db, monkeypatch):
    _enable_real_config(monkeypatch, recipient="+919000000001")
    _set_opt_in()
    request_count = 0

    async def fake_post(self, url, **kwargs):
        nonlocal request_count
        request_count += 1
        raise AssertionError("must not send to a customer phone")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = asyncio.run(whatsapp_service.notify_confirmed_order(_confirmation()))

    assert result == {
        "status": "failed",
        "simulated": False,
        "error_code": "test_recipient_matches_customer",
    }
    assert request_count == 0
