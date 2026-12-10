import logging
import os
import re
import sqlite3
from typing import Any

import httpx

from database.db import ensure_whatsapp_schema, get_connection

logger = logging.getLogger(__name__)

ORDER_CONFIRMED_EVENT = "ORDER_CONFIRMED"

_WHATSAPP_ENV_VARS = (
    "WHATSAPP_MODE",
    "META_WHATSAPP_ACCESS_TOKEN",
    "META_WHATSAPP_PHONE_NUMBER_ID",
    "META_WHATSAPP_API_VERSION",
    "META_WHATSAPP_TEST_RECIPIENT",
    "META_WHATSAPP_TEMPLATE_NAME",
    "META_WHATSAPP_TEMPLATE_LANGUAGE",
)


def _normalize_phone(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return "91" + digits
    return digits


def _get_configuration() -> tuple[str, dict[str, str], str | None]:
    mode = os.getenv("WHATSAPP_MODE", "").strip().lower()
    if mode not in {"", "demo", "real"}:
        return "invalid", {}, "invalid_mode"
    if mode == "demo":
        return "simulated", {}, None

    token = os.getenv("META_WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.getenv("META_WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not token and not phone_number_id and mode != "real":
        return "simulated", {}, None

    api_version = os.getenv("META_WHATSAPP_API_VERSION", "").strip()
    recipient = os.getenv("META_WHATSAPP_TEST_RECIPIENT", "").strip()
    template_name = os.getenv("META_WHATSAPP_TEMPLATE_NAME", "").strip()
    template_language = os.getenv("META_WHATSAPP_TEMPLATE_LANGUAGE", "").strip()

    if not all((token, phone_number_id, api_version, recipient, template_name, template_language)):
        return "invalid", {}, "incomplete_configuration"
    if not re.fullmatch(r"v\d+\.\d+", api_version):
        return "invalid", {}, "invalid_api_version"
    if not phone_number_id.isdigit():
        return "invalid", {}, "invalid_phone_number_id"
    if not re.fullmatch(r"\+[1-9]\d{7,14}", recipient):
        return "invalid", {}, "invalid_test_recipient"
    if not re.fullmatch(r"[A-Za-z0-9_]+", template_name):
        return "invalid", {}, "invalid_template_name"

    return "real", {
        "access_token": token,
        "phone_number_id": phone_number_id,
        "api_version": api_version,
        "recipient": recipient,
        "template_name": template_name,
        "template_language": template_language,
    }, None


def _duplicate_result(row: sqlite3.Row) -> dict[str, Any]:
    status = str(row["status"])
    return {
        "status": status,
        "simulated": status == "simulated",
        "duplicate": True,
        "provider_message_id": row["provider_message_id"],
    }


def _set_status(
    order_id: str,
    event_type: str,
    status: str,
    error_code: str | None = None,
    provider_message_id: str | None = None,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE whatsapp_notifications
            SET status = ?, error_code = ?, provider_message_id = ?, updated_at = CURRENT_TIMESTAMP
            WHERE order_id = ? AND event_type = ? AND status = 'sending'
            """,
            (status, error_code, provider_message_id, order_id, event_type),
        )


def _template_payload(
    recipient: str,
    template_name: str,
    template_language: str,
    customer_name: str,
    order_id: str,
    amount: float,
    points_earned: int,
) -> dict[str, Any]:
    """Use an approved body template with this content:
    KiranaMate Store
    Customer: {{1}}
    Order ID: {{2}}
    Final bill amount (INR): {{3}}
    Reward points earned: {{4}}
    Thank you for shopping with us!
    """
    return {
        "messaging_product": "whatsapp",
        "to": recipient.lstrip("+"),
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": template_language},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": customer_name},
                        {"type": "text", "text": order_id},
                        {"type": "text", "text": f"{amount:.2f}"},
                        {"type": "text", "text": str(points_earned)},
                    ],
                }
            ],
        },
    }


async def notify_confirmed_order(confirmation: dict[str, Any]) -> dict[str, Any]:
    """Send or simulate one notification for an already-confirmed order."""
    order = confirmation.get("order") or {}
    rewards = confirmation.get("kiranacircle_rewards") or {}
    order_id = str(order.get("id") or "").strip()
    customer_id = str(order.get("customer_id") or rewards.get("customer_id") or "").strip()
    if confirmation.get("confirmed") is not True or not order_id or not customer_id:
        return {"status": "skipped", "simulated": False}

    ensure_whatsapp_schema()
    mode, config, config_error = _get_configuration()

    with get_connection() as conn:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        try:
            existing = conn.execute(
                """
                SELECT status, provider_message_id
                FROM whatsapp_notifications
                WHERE order_id = ? AND event_type = ?
                """,
                (order_id, ORDER_CONFIRMED_EVENT),
            ).fetchone()
            if existing is not None:
                conn.execute("COMMIT")
                return _duplicate_result(existing)

            customer = conn.execute(
                """
                SELECT c.name, c.phone, c.whatsapp_opt_in, o.total, o.status
                FROM customers c
                JOIN orders o ON o.customer_id = c.id
                WHERE c.id = ? AND o.id = ?
                """,
                (customer_id, order_id),
            ).fetchone()
            if customer is None or customer["status"] != "CONFIRMED":
                conn.execute("ROLLBACK")
                return {"status": "skipped", "simulated": False}

            status = "sending"
            db_mode = "real"
            error_code = config_error
            if mode == "simulated":
                status = "simulated"
                db_mode = "simulated"
            elif mode == "invalid":
                status = "failed"
            elif not bool(customer["whatsapp_opt_in"]):
                status = "skipped_opt_out"
            else:
                configured_recipient = _normalize_phone(config["recipient"])
                customer_phones = conn.execute(
                    "SELECT phone FROM customers WHERE phone IS NOT NULL"
                ).fetchall()
                if any(_normalize_phone(row["phone"]) == configured_recipient for row in customer_phones):
                    status = "failed"
                    error_code = "test_recipient_matches_customer"

            conn.execute(
                """
                INSERT INTO whatsapp_notifications (order_id, event_type, status, mode, error_code)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, ORDER_CONFIRMED_EVENT, status, db_mode, error_code),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    if status != "sending":
        return {
            "status": status,
            "simulated": status == "simulated",
            **({"error_code": error_code} if error_code else {}),
        }

    message_payload = _template_payload(
        config["recipient"],
        config["template_name"],
        config["template_language"],
        str(customer["name"]),
        order_id,
        float(customer["total"]),
        int(rewards.get("customer_points_earned", 0)),
    )
    url = (
        f"https://graph.facebook.com/{config['api_version']}/"
        f"{config['phone_number_id']}/messages"
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {config['access_token']}"},
                json=message_payload,
            )
    except httpx.TimeoutException:
        logger.warning("WhatsApp outcome is uncertain for order %s after timeout", order_id)
        try:
            _set_status(order_id, ORDER_CONFIRMED_EVENT, "uncertain", "timeout")
        except sqlite3.Error:
            logger.exception("Could not persist uncertain WhatsApp outcome for order %s", order_id)
        return {"status": "uncertain", "simulated": False}
    except httpx.TransportError:
        logger.warning("WhatsApp outcome is uncertain for order %s after transport failure", order_id)
        try:
            _set_status(order_id, ORDER_CONFIRMED_EVENT, "uncertain", "transport_error")
        except sqlite3.Error:
            logger.exception("Could not persist uncertain WhatsApp outcome for order %s", order_id)
        return {"status": "uncertain", "simulated": False}

    if not response.is_success:
        error_code = f"http_{response.status_code}"
        try:
            body = response.json()
            meta_error = body.get("error", {}) if isinstance(body, dict) else {}
            if isinstance(meta_error, dict) and meta_error.get("code") is not None:
                error_code = f"meta_{meta_error['code']}"
        except ValueError:
            pass
        try:
            _set_status(order_id, ORDER_CONFIRMED_EVENT, "failed", error_code)
        except sqlite3.Error:
            logger.exception("Could not persist WhatsApp API failure for order %s", order_id)
        logger.warning("Meta WhatsApp API rejected notification for order %s (%s)", order_id, error_code)
        return {"status": "failed", "simulated": False, "error_code": error_code}

    try:
        body = response.json()
    except ValueError:
        body = {}
    messages = body.get("messages", []) if isinstance(body, dict) else []
    provider_message_id = (
        str(messages[0].get("id"))
        if messages and isinstance(messages[0], dict) and messages[0].get("id")
        else None
    )
    if provider_message_id is None:
        try:
            _set_status(
                order_id, ORDER_CONFIRMED_EVENT, "uncertain", "missing_provider_message_id"
            )
        except sqlite3.Error:
            logger.exception("Could not persist uncertain WhatsApp outcome for order %s", order_id)
        return {"status": "uncertain", "simulated": False}

    try:
        _set_status(
            order_id, ORDER_CONFIRMED_EVENT, "sent", provider_message_id=provider_message_id
        )
    except sqlite3.Error:
        logger.exception("Meta accepted notification but its status could not be persisted for order %s", order_id)
        return {"status": "uncertain", "simulated": False}
    return {
        "status": "sent",
        "simulated": False,
        "provider_message_id": provider_message_id,
    }
