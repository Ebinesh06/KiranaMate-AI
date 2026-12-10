import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mcp.server.mcpserver import MCPServer
from database.db import REDEMPTION_POINTS, REDEMPTION_VALUE, get_connection

mcp = MCPServer("Kirana Customer Memory Server")


def _get_customer_row(conn, customer_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT id, name, phone FROM customers WHERE LOWER(id) = LOWER(?)",
        (customer_id.strip(),),
    ).fetchone()
    return dict(row) if row else None


@mcp.tool()
def get_customer_details(customer_id: str) -> dict[str, Any]:
    """Retrieve customer profile details and current KiranaCircle reward points."""
    with get_connection() as conn:
        customer = _get_customer_row(conn, customer_id)
        if customer is None:
            return {
                "found": False,
                "message": f"Customer '{customer_id}' was not found.",
            }

        acct = conn.execute(
            """
            SELECT points
            FROM reward_accounts
            WHERE owner_type = 'CUSTOMER' AND owner_id = ?
            """,
            (customer["id"],),
        ).fetchone()
        points = int(acct["points"]) if acct else 0

        order_stats = conn.execute(
            """
            SELECT COUNT(*) AS completed_orders, COALESCE(SUM(total), 0) AS total_spent
            FROM orders
            WHERE customer_id = ? AND status = 'CONFIRMED'
            """,
            (customer["id"],),
        ).fetchone()

    return {
        "found": True,
        "customer": customer,
        "reward_points": points,
        "redeemable_discount": (points // REDEMPTION_POINTS) * REDEMPTION_VALUE,
        "completed_orders": order_stats["completed_orders"],
        "total_spent": order_stats["total_spent"],
    }


@mcp.tool()
def get_purchase_history(customer_id: str, limit: int = 10) -> dict[str, Any]:
    """Retrieve a customer's previous confirmed orders and their line items."""
    safe_limit = max(1, min(int(limit), 50))
    with get_connection() as conn:
        customer = _get_customer_row(conn, customer_id)
        if customer is None:
            return {
                "found": False,
                "message": f"Customer '{customer_id}' was not found.",
            }

        orders_rows = conn.execute(
            """
            SELECT id, customer_id, subtotal, discount, points_redeemed, total, status, created_at
            FROM orders
            WHERE customer_id = ? AND status = 'CONFIRMED'
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (customer["id"], safe_limit),
        ).fetchall()

        orders: list[dict[str, Any]] = []
        for order_row in orders_rows:
            order_dict = dict(order_row)
            items_rows = conn.execute(
                """
                SELECT oi.product_id, p.name AS product_name, p.category, oi.quantity, oi.unit_price,
                       (oi.quantity * oi.unit_price) AS line_total
                FROM order_items oi
                JOIN products p ON p.id = oi.product_id
                WHERE oi.order_id = ?
                ORDER BY oi.id
                """,
                (order_dict["id"],),
            ).fetchall()
            order_dict["items"] = [dict(r) for r in items_rows]
            orders.append(order_dict)

    return {
        "found": True,
        "customer": customer,
        "count": len(orders),
        "orders": orders,
    }


@mcp.tool()
def get_previous_products(customer_id: str, query: str = "") -> dict[str, Any]:
    """Identify products previously purchased by a customer, optionally filtered by product name or category.

    Useful for resolving references like 'pichli baar wala biscuit' (last time's biscuit).
    """
    with get_connection() as conn:
        customer = _get_customer_row(conn, customer_id)
        if customer is None:
            return {
                "found": False,
                "message": f"Customer '{customer_id}' was not found.",
            }

        cleaned = query.strip()
        params: list[Any] = [customer["id"]]
        filter_sql = ""
        if cleaned:
            like = f"%{cleaned}%"
            filter_sql = "AND (LOWER(p.name) LIKE LOWER(?) OR LOWER(p.category) LIKE LOWER(?))"
            params.extend([like, like])

        rows = conn.execute(
            f"""
            SELECT p.id AS product_id,
                   p.name AS product_name,
                   p.category,
                   p.price AS current_price,
                   p.stock AS current_stock,
                   SUM(oi.quantity) AS total_quantity_bought,
                   COUNT(DISTINCT o.id) AS order_count,
                   MAX(o.created_at) AS last_purchased_at,
                   (
                       SELECT oi2.quantity
                       FROM order_items oi2
                       JOIN orders o2 ON o2.id = oi2.order_id
                       WHERE o2.customer_id = o.customer_id
                         AND o2.status = 'CONFIRMED'
                         AND oi2.product_id = p.id
                       ORDER BY o2.created_at DESC, o2.id DESC
                       LIMIT 1
                   ) AS last_quantity
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN products p ON p.id = oi.product_id
            WHERE o.customer_id = ? AND o.status = 'CONFIRMED'
            {filter_sql}
            GROUP BY p.id, p.name, p.category, p.price, p.stock
            ORDER BY last_purchased_at DESC, order_count DESC
            """,
            params,
        ).fetchall()

    products = [dict(r) for r in rows]
    return {
        "found": True,
        "customer_id": customer["id"],
        "query": query,
        "count": len(products),
        "previous_products": products,
        "most_recent_match": products[0] if products else None,
    }


@mcp.tool()
def get_reward_balance(customer_id: str) -> dict[str, Any]:
    """Retrieve a customer's KiranaCircle reward balance, redemption eligibility, and reward history."""
    with get_connection() as conn:
        customer = _get_customer_row(conn, customer_id)
        if customer is None:
            return {
                "found": False,
                "message": f"Customer '{customer_id}' was not found.",
            }

        acct = conn.execute(
            """
            SELECT id, points
            FROM reward_accounts
            WHERE owner_type = 'CUSTOMER' AND owner_id = ?
            """,
            (customer["id"],),
        ).fetchone()

        if acct is None:
            return {
                "found": True,
                "customer_id": customer["id"],
                "points": 0,
                "can_redeem": False,
                "redeemable_units": 0,
                "redeemable_discount": 0,
                "transactions": [],
            }

        tx_rows = conn.execute(
            """
            SELECT order_id, transaction_type, points, description, created_at
            FROM reward_transactions
            WHERE account_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 20
            """,
            (acct["id"],),
        ).fetchall()

    points = int(acct["points"])
    redeemable_units = points // REDEMPTION_POINTS
    return {
        "found": True,
        "customer_id": customer["id"],
        "customer_name": customer["name"],
        "points": points,
        "can_redeem": redeemable_units > 0,
        "redeemable_units": redeemable_units,
        "redeemable_discount": redeemable_units * REDEMPTION_VALUE,
        "redemption_rule": f"{REDEMPTION_POINTS} points = ₹{REDEMPTION_VALUE} discount",
        "transactions": [dict(r) for r in tx_rows],
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
