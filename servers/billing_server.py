import logging
import sqlite3
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mcp.server.mcpserver import MCPServer
from database.db import (
    CUSTOMER_POINTS_PER_100,
    REDEMPTION_POINTS,
    REDEMPTION_VALUE,
    SHOPKEEPER_ID,
    SHOPKEEPER_POINTS_PER_ORDER,
    get_connection,
)
from services.whatsapp_service import notify_confirmed_order

logger = logging.getLogger(__name__)
mcp = MCPServer("Kirana Billing Server")


def _resolve_product(conn: sqlite3.Connection, item: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    product_id = item.get("product_id")
    product_name = str(item.get("product_name", "")).strip()

    if product_id is not None:
        row = conn.execute(
            "SELECT id, name, category, price, stock FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if row is None:
            return None, f"Product ID {product_id} not found."
        return dict(row), None

    if not product_name:
        return None, "Each item must provide 'product_name' or 'product_id'."

    exact = conn.execute(
        "SELECT id, name, category, price, stock FROM products WHERE LOWER(name) = LOWER(?)",
        (product_name,),
    ).fetchone()
    if exact is not None:
        return dict(exact), None

    matches = conn.execute(
        """
        SELECT id, name, category, price, stock
        FROM products
        WHERE LOWER(name) LIKE LOWER(?)
        ORDER BY name
        """,
        (f"%{product_name}%",),
    ).fetchall()

    if not matches:
        return None, f"Product '{product_name}' not found."
    if len(matches) > 1:
        names = ", ".join(m["name"] for m in matches)
        return None, f"Ambiguous product '{product_name}'. Matches: {names}."
    return dict(matches[0]), None


def _validate_and_price_items(
    conn: sqlite3.Connection, items: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not items:
        return [], [{"error": "Order must contain at least one item."}]

    aggregated: dict[int, int] = {}
    resolved_products: dict[int, dict[str, Any]] = {}
    errors: list[dict[str, Any]] = []

    for item in items:
        raw_qty = item.get("quantity", 1)
        try:
            qty = int(raw_qty)
        except (TypeError, ValueError):
            errors.append({"item": item, "error": f"Invalid quantity: {raw_qty}"})
            continue
        if qty <= 0:
            errors.append({"item": item, "error": f"Quantity must be positive, got {qty}."})
            continue

        product, err = _resolve_product(conn, item)
        if err or product is None:
            errors.append({"item": item, "error": err or "Product resolution failed."})
            continue

        pid = int(product["id"])
        resolved_products[pid] = product
        aggregated[pid] = aggregated.get(pid, 0) + qty

    priced_items: list[dict[str, Any]] = []
    for pid, qty in aggregated.items():
        product = resolved_products[pid]
        if product["stock"] < qty:
            errors.append(
                {
                    "product_id": pid,
                    "product_name": product["name"],
                    "requested_quantity": qty,
                    "available_stock": product["stock"],
                    "error": (
                        f"Insufficient stock for '{product['name']}': "
                        f"requested {qty}, available {product['stock']}."
                    ),
                }
            )
            continue

        line_total = round(float(product["price"]) * qty, 2)
        priced_items.append(
            {
                "product_id": pid,
                "product_name": product["name"],
                "category": product["category"],
                "quantity": qty,
                "unit_price": float(product["price"]),
                "line_total": line_total,
                "available_stock": int(product["stock"]),
            }
        )

    return priced_items, errors


def _ensure_reward_account(conn: sqlite3.Connection, owner_type: str, owner_id: str) -> int:
    conn.execute(
        """
        INSERT OR IGNORE INTO reward_accounts (owner_type, owner_id, points)
        VALUES (?, ?, 0)
        """,
        (owner_type, owner_id),
    )
    row = conn.execute(
        "SELECT id FROM reward_accounts WHERE owner_type = ? AND owner_id = ?",
        (owner_type, owner_id),
    ).fetchone()
    return int(row["id"])


def _get_order_snapshot(conn: sqlite3.Connection, order_id: str) -> dict[str, Any] | None:
    order_row = conn.execute(
        """
        SELECT id, customer_id, subtotal, discount, points_redeemed, total, status,
               created_at, customer_approved_at
        FROM orders
        WHERE id = ?
        """,
        (order_id,),
    ).fetchone()
    if order_row is None:
        return None
    order = dict(order_row)
    if order["subtotal"] is None:
        order["subtotal"] = order["total"]
    items = conn.execute(
        """
        SELECT oi.product_id, p.name AS product_name, p.category, oi.quantity, oi.unit_price,
               ROUND(oi.quantity * oi.unit_price, 2) AS line_total
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        WHERE oi.order_id = ?
        ORDER BY oi.id
        """,
        (order_id,),
    ).fetchall()
    order["items"] = [dict(r) for r in items]
    return order


@mcp.tool()
def calculate_order_total(items: list[dict[str, Any]], customer_id: str = "C001") -> dict[str, Any]:
    """Validate stock and calculate itemized totals for a proposed order without creating or confirming it."""
    with get_connection() as conn:
        cust = conn.execute(
            "SELECT id, name FROM customers WHERE LOWER(id) = LOWER(?)",
            (customer_id.strip(),),
        ).fetchone()
        if cust is None:
            return {"valid": False, "error": f"Customer '{customer_id}' not found."}

        priced_items, errors = _validate_and_price_items(conn, items)
        subtotal = round(sum(i["line_total"] for i in priced_items), 2)

        acct = conn.execute(
            "SELECT points FROM reward_accounts WHERE owner_type = 'CUSTOMER' AND owner_id = ?",
            (cust["id"],),
        ).fetchone()
        cust_points = int(acct["points"]) if acct else 0

    if errors:
        return {
            "valid": False,
            "customer_id": cust["id"],
            "customer_name": cust["name"],
            "items": priced_items,
            "subtotal": subtotal,
            "errors": errors,
        }

    estimated_earn = int(subtotal // 100) * CUSTOMER_POINTS_PER_100
    return {
        "valid": True,
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "items": priced_items,
        "subtotal": subtotal,
        "total": subtotal,
        "estimated_points_to_earn": estimated_earn,
        "customer_reward_points": cust_points,
        "can_redeem_points": cust_points >= REDEMPTION_POINTS,
    }


@mcp.tool()
def create_pending_order(customer_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Create a PENDING order awaiting explicit customer approval. Does not deduct stock or award points."""
    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")

        cust = conn.execute(
            "SELECT id, name FROM customers WHERE LOWER(id) = LOWER(?)",
            (customer_id.strip(),),
        ).fetchone()
        if cust is None:
            conn.execute("ROLLBACK")
            return {"created": False, "error": f"Customer '{customer_id}' not found."}

        priced_items, errors = _validate_and_price_items(conn, items)
        if errors:
            conn.execute("ROLLBACK")
            return {
                "created": False,
                "customer_id": cust["id"],
                "errors": errors,
                "message": "Order could not be prepared due to stock or product validation errors.",
            }

        subtotal = round(sum(i["line_total"] for i in priced_items), 2)
        order_id = f"ORD-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        conn.execute(
            """
            INSERT INTO orders (id, customer_id, subtotal, discount, points_redeemed, total, status)
            VALUES (?, ?, ?, 0, 0, ?, 'PENDING')
            """,
            (order_id, cust["id"], subtotal, subtotal),
        )
        for item in priced_items:
            conn.execute(
                """
                INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, item["product_id"], item["quantity"], item["unit_price"]),
            )

        snapshot = _get_order_snapshot(conn, order_id)
        conn.execute("COMMIT")
        return {
            "created": True,
            "requires_approval": True,
            "order": snapshot,
            "estimated_points_to_earn": int(subtotal // 100) * CUSTOMER_POINTS_PER_100,
            "message": f"Draft bill {order_id} created (₹{subtotal:.2f}). Awaiting explicit customer approval.",
        }
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return {"created": False, "error": f"Failed to create pending order: {exc}"}
    finally:
        conn.close()


@mcp.tool()
def redeem_points(order_id: str, points_to_redeem: int = REDEMPTION_POINTS) -> dict[str, Any]:
    """Redeem customer KiranaCircle loyalty points (100 points = ₹10 discount) on a PENDING order."""
    try:
        points = int(points_to_redeem)
    except (TypeError, ValueError):
        return {"redeemed": False, "error": "points_to_redeem must be an integer."}

    if points < REDEMPTION_POINTS or points % REDEMPTION_POINTS != 0:
        return {
            "redeemed": False,
            "error": f"Points must be a positive multiple of {REDEMPTION_POINTS} ({REDEMPTION_POINTS} pts = ₹{REDEMPTION_VALUE}).",
        }

    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")

        order = _get_order_snapshot(conn, order_id.strip())
        if order is None:
            conn.execute("ROLLBACK")
            return {"redeemed": False, "error": f"Order '{order_id}' not found."}

        if order["status"] != "PENDING":
            conn.execute("ROLLBACK")
            return {
                "redeemed": False,
                "error": f"Points can only be redeemed on a PENDING order (current status: {order['status']}).",
            }

        if int(order.get("points_redeemed") or 0) > 0:
            conn.execute("ROLLBACK")
            return {
                "redeemed": False,
                "error": f"Points have already been redeemed on order '{order_id}'.",
            }

        acct_id = _ensure_reward_account(conn, "CUSTOMER", order["customer_id"])
        acct = conn.execute("SELECT points FROM reward_accounts WHERE id = ?", (acct_id,)).fetchone()
        current_points = int(acct["points"])
        if current_points < points:
            conn.execute("ROLLBACK")
            return {
                "redeemed": False,
                "error": f"Insufficient points: have {current_points}, requested {points}.",
                "available_points": current_points,
            }

        requested_discount = (points // REDEMPTION_POINTS) * REDEMPTION_VALUE
        subtotal = float(order["subtotal"])
        if subtotal <= 0:
            conn.execute("ROLLBACK")
            return {"redeemed": False, "error": "Order subtotal must be greater than zero."}

        applied_discount = round(min(float(requested_discount), subtotal), 2)
        new_total = round(max(0.0, subtotal - applied_discount), 2)

        try:
            conn.execute(
                """
                INSERT INTO reward_transactions
                (account_id, order_id, transaction_type, points, description)
                VALUES (?, ?, 'REDEEM', ?, ?)
                """,
                (
                    acct_id,
                    order_id,
                    -points,
                    f"Redeemed {points} points for ₹{applied_discount:.2f} discount on {order_id}",
                ),
            )
        except sqlite3.IntegrityError:
            conn.execute("ROLLBACK")
            return {"redeemed": False, "error": f"Duplicate redemption prevented for order '{order_id}'."}

        cur = conn.execute(
            "UPDATE reward_accounts SET points = points - ? WHERE id = ? AND points >= ?",
            (points, acct_id, points),
        )
        if cur.rowcount != 1:
            conn.execute("ROLLBACK")
            return {"redeemed": False, "error": "Insufficient reward balance during deduction."}

        conn.execute(
            """
            UPDATE orders
            SET discount = ?, points_redeemed = ?, total = ?
            WHERE id = ? AND status = 'PENDING'
            """,
            (applied_discount, points, new_total, order_id),
        )

        updated_acct = conn.execute("SELECT points FROM reward_accounts WHERE id = ?", (acct_id,)).fetchone()
        updated_order = _get_order_snapshot(conn, order_id)
        conn.execute("COMMIT")

        return {
            "redeemed": True,
            "order": updated_order,
            "points_redeemed": points,
            "discount_applied": applied_discount,
            "remaining_customer_points": int(updated_acct["points"]),
        }
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return {"redeemed": False, "error": f"Failed to redeem points: {exc}"}
    finally:
        conn.close()


@mcp.tool()
def confirm_order(order_id: str, customer_approved: bool = False) -> dict[str, Any]:
    """Record explicit customer approval and move a PENDING order to AWAITING_SHOPKEEPER.

    This step does not deduct inventory or award points. Repeated approval is idempotent.
    """
    if customer_approved is not True:
        return {
            "approved": False,
            "error": "Explicit customer approval (customer_approved=True) is required.",
        }

    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")

        order = _get_order_snapshot(conn, order_id.strip())
        if order is None:
            conn.execute("ROLLBACK")
            return {"approved": False, "error": f"Order '{order_id}' not found."}

        if order["status"] in {"AWAITING_SHOPKEEPER", "CONFIRMED"}:
            conn.execute("COMMIT")
            return {
                "approved": True,
                "awaiting_shopkeeper": order["status"] == "AWAITING_SHOPKEEPER",
                "duplicate": True,
                "order": order,
            }

        if order["status"] != "PENDING":
            conn.execute("ROLLBACK")
            return {
                "approved": False,
                "invalid_transition": True,
                "error": f"Cannot approve order '{order_id}' with status '{order['status']}'.",
            }

        status_cur = conn.execute(
            """
            UPDATE orders
            SET status = 'AWAITING_SHOPKEEPER', customer_approved_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'PENDING'
            """,
            (order["id"],),
        )
        if status_cur.rowcount != 1:
            conn.execute("ROLLBACK")
            return {
                "approved": False,
                "error": f"Order '{order_id}' could not be transitioned to AWAITING_SHOPKEEPER.",
            }

        approved_order = _get_order_snapshot(conn, order["id"])
        conn.execute("COMMIT")
        return {
            "approved": True,
            "awaiting_shopkeeper": True,
            "duplicate": False,
            "order": approved_order,
        }
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return {"approved": False, "error": f"Failed to record customer approval: {exc}"}
    finally:
        conn.close()


@mcp.tool()
async def accept_order(order_id: str) -> dict[str, Any]:
    """Accept an AWAITING_SHOPKEEPER order, deduct stock, and award rewards atomically."""
    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")

        order = _get_order_snapshot(conn, order_id.strip())
        if order is None:
            conn.execute("ROLLBACK")
            return {"accepted": False, "error": f"Order '{order_id}' not found."}

        if order["status"] == "CONFIRMED":
            conn.execute("ROLLBACK")
            return {
                "accepted": False,
                "duplicate": True,
                "error": f"Order '{order_id}' is already confirmed.",
            }
        if order["status"] != "AWAITING_SHOPKEEPER":
            conn.execute("ROLLBACK")
            return {
                "accepted": False,
                "invalid_transition": True,
                "error": (
                    f"Cannot accept order '{order_id}' with status '{order['status']}'. "
                    "Customer approval is required first."
                ),
            }
        if not order["items"]:
            conn.execute("ROLLBACK")
            return {"accepted": False, "error": f"Order '{order_id}' has no items."}

        deducted_items: list[dict[str, Any]] = []
        for item in order["items"]:
            cur = conn.execute(
                """
                UPDATE products
                SET stock = stock - ?
                WHERE id = ? AND stock >= ?
                """,
                (item["quantity"], item["product_id"], item["quantity"]),
            )
            if cur.rowcount != 1:
                prod = conn.execute(
                    "SELECT stock FROM products WHERE id = ?", (item["product_id"],)
                ).fetchone()
                avail = int(prod["stock"]) if prod else 0
                conn.execute("ROLLBACK")
                return {
                    "accepted": False,
                    "error": (
                        f"Insufficient stock for '{item['product_name']}' during acceptance: "
                        f"requested {item['quantity']}, available {avail}."
                    ),
                }
            updated_prod = conn.execute(
                "SELECT stock FROM products WHERE id = ?", (item["product_id"],)
            ).fetchone()
            deducted_items.append(
                {
                    "product_id": item["product_id"],
                    "product_name": item["product_name"],
                    "quantity_deducted": item["quantity"],
                    "remaining_stock": int(updated_prod["stock"]),
                }
            )

        status_cur = conn.execute(
            "UPDATE orders SET status = 'CONFIRMED' WHERE id = ? AND status = 'AWAITING_SHOPKEEPER'",
            (order["id"],),
        )
        if status_cur.rowcount != 1:
            conn.execute("ROLLBACK")
            return {"accepted": False, "error": f"Order '{order_id}' could not be accepted."}

        # Dual-sided KiranaCircle rewards are committed with the stock deduction.
        final_total = float(order["total"])
        cust_points_earned = int(final_total // 100) * CUSTOMER_POINTS_PER_100
        cust_acct_id = _ensure_reward_account(conn, "CUSTOMER", order["customer_id"])

        if cust_points_earned > 0:
            conn.execute(
                """
                INSERT INTO reward_transactions
                (account_id, order_id, transaction_type, points, description)
                VALUES (?, ?, 'EARN', ?, ?)
                """,
                (
                    cust_acct_id,
                    order["id"],
                    cust_points_earned,
                    f"Earned {cust_points_earned} points on confirmed order {order['id']} (₹{final_total:.2f})",
                ),
            )
            conn.execute(
                "UPDATE reward_accounts SET points = points + ? WHERE id = ?",
                (cust_points_earned, cust_acct_id),
            )

        shop_acct_id = _ensure_reward_account(conn, "SHOPKEEPER", SHOPKEEPER_ID)
        conn.execute(
            """
            INSERT INTO reward_transactions
            (account_id, order_id, transaction_type, points, description)
            VALUES (?, ?, 'SHOPKEEPER_BONUS', ?, ?)
            """,
            (
                shop_acct_id,
                order["id"],
                SHOPKEEPER_POINTS_PER_ORDER,
                f"Business point for completed order {order['id']}",
            ),
        )
        conn.execute(
            "UPDATE reward_accounts SET points = points + ? WHERE id = ?",
            (SHOPKEEPER_POINTS_PER_ORDER, shop_acct_id),
        )

        cust_bal = conn.execute("SELECT points FROM reward_accounts WHERE id = ?", (cust_acct_id,)).fetchone()
        shop_bal = conn.execute("SELECT points FROM reward_accounts WHERE id = ?", (shop_acct_id,)).fetchone()
        confirmed_order = _get_order_snapshot(conn, order["id"])
        rewards = {
            "customer_id": order["customer_id"],
            "customer_points_earned": cust_points_earned,
            "customer_total_points": int(cust_bal["points"]),
            "shopkeeper_id": SHOPKEEPER_ID,
            "shopkeeper_points_earned": SHOPKEEPER_POINTS_PER_ORDER,
            "shopkeeper_total_points": int(shop_bal["points"]),
        }

        conn.execute("COMMIT")

        try:
            notification = await notify_confirmed_order(
                {
                    "confirmed": True,
                    "order": confirmed_order,
                    "kiranacircle_rewards": rewards,
                }
            )
        except Exception:
            logger.exception(
                "WhatsApp notification processing failed for confirmed order %s",
                order["id"],
            )
            notification = {"status": "unavailable", "simulated": False}

        return {
            "accepted": True,
            "confirmed": True,
            "order": confirmed_order,
            "inventory_deducted": deducted_items,
            "kiranacircle_rewards": rewards,
            "whatsapp_notification": notification,
        }
    except sqlite3.IntegrityError as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return {"accepted": False, "error": f"Duplicate reward/order integrity violation: {exc}"}
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return {"accepted": False, "error": f"Failed to accept order: {exc}"}
    finally:
        conn.close()


@mcp.tool()
def reject_order(order_id: str) -> dict[str, Any]:
    """Reject an AWAITING_SHOPKEEPER order without deducting stock or awarding rewards."""
    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        order = _get_order_snapshot(conn, order_id.strip())
        if order is None:
            conn.execute("ROLLBACK")
            return {"rejected": False, "error": f"Order '{order_id}' not found."}
        if order["status"] == "REJECTED":
            conn.execute("ROLLBACK")
            return {
                "rejected": False,
                "duplicate": True,
                "error": f"Order '{order_id}' is already rejected.",
            }
        if order["status"] != "AWAITING_SHOPKEEPER":
            conn.execute("ROLLBACK")
            return {
                "rejected": False,
                "invalid_transition": True,
                "error": f"Cannot reject order '{order_id}' with status '{order['status']}'.",
            }

        status_cur = conn.execute(
            "UPDATE orders SET status = 'REJECTED' WHERE id = ? AND status = 'AWAITING_SHOPKEEPER'",
            (order["id"],),
        )
        if status_cur.rowcount != 1:
            conn.execute("ROLLBACK")
            return {"rejected": False, "error": f"Order '{order_id}' could not be rejected."}

        rejected_order = _get_order_snapshot(conn, order["id"])
        conn.execute("COMMIT")
        return {"rejected": True, "order": rejected_order}
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return {"rejected": False, "error": f"Failed to reject order: {exc}"}
    finally:
        conn.close()


@mcp.tool()
def get_order_status(order_id: str) -> dict[str, Any]:
    """Retrieve order details, line items, and current status by order ID."""
    with get_connection() as conn:
        order = _get_order_snapshot(conn, order_id.strip())
    if order is None:
        return {"found": False, "error": f"Order '{order_id}' not found."}
    return {"found": True, "order": order}


@mcp.tool()
def get_shopkeeper_rewards(shopkeeper_id: str = SHOPKEEPER_ID) -> dict[str, Any]:
    """Retrieve the shopkeeper's independent KiranaCircle business points account and transactions."""
    with get_connection() as conn:
        acct = conn.execute(
            "SELECT id, points FROM reward_accounts WHERE owner_type = 'SHOPKEEPER' AND owner_id = ?",
            (shopkeeper_id.strip(),),
        ).fetchone()
        if acct is None:
            return {
                "found": False,
                "shopkeeper_id": shopkeeper_id,
                "business_points": 0,
                "transactions": [],
            }
        txs = conn.execute(
            """
            SELECT order_id, transaction_type, points, description, created_at
            FROM reward_transactions
            WHERE account_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 20
            """,
            (acct["id"],),
        ).fetchall()
    return {
        "found": True,
        "shopkeeper_id": shopkeeper_id,
        "business_points": int(acct["points"]),
        "transactions": [dict(r) for r in txs],
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
