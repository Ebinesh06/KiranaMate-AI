import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mcp.server.mcpserver import MCPServer
from database.db import get_connection

mcp = MCPServer("Kirana Inventory Server")


def _find_matching_products(conn, query: str) -> list[dict[str, Any]]:
    cleaned = query.strip()
    if not cleaned or cleaned.lower() in {"all", "*"}:
        rows = conn.execute(
            """
            SELECT id, name, category, price, stock
            FROM products
            ORDER BY name
            """
        ).fetchall()
        return [dict(row) for row in rows]

    exact_rows = conn.execute(
        """
        SELECT id, name, category, price, stock
        FROM products
        WHERE LOWER(name) = LOWER(?)
        ORDER BY name
        """,
        (cleaned,),
    ).fetchall()
    if exact_rows:
        return [dict(row) for row in exact_rows]

    like_pattern = f"%{cleaned}%"
    rows = conn.execute(
        """
        SELECT id, name, category, price, stock
        FROM products
        WHERE LOWER(name) LIKE LOWER(?) OR LOWER(category) LIKE LOWER(?)
        ORDER BY name
        LIMIT 20
        """,
        (like_pattern, like_pattern),
    ).fetchall()
    if rows:
        return [dict(row) for row in rows]

    # Token fallback for casual queries like "parle biscuit" or "maggi noodles"
    tokens = [tok for tok in cleaned.lower().split() if len(tok) >= 2]
    if not tokens:
        return []
    clauses = " OR ".join(["LOWER(name) LIKE ? OR LOWER(category) LIKE ?" for _ in tokens])
    params: list[str] = []
    for tok in tokens:
        params.extend([f"%{tok}%", f"%{tok}%"])
    rows = conn.execute(
        f"""
        SELECT id, name, category, price, stock
        FROM products
        WHERE {clauses}
        ORDER BY name
        LIMIT 20
        """,
        params,
    ).fetchall()
    return [dict(row) for row in rows]


@mcp.tool()
def search_products(query: str = "") -> dict[str, Any]:
    """Search the kirana store catalogue by product name or category. Pass empty string for all products."""
    with get_connection() as conn:
        products = _find_matching_products(conn, query)

    return {
        "query": query,
        "count": len(products),
        "products": products,
    }


@mcp.tool()
def check_stock(product_name: str) -> dict[str, Any]:
    """Check the current price and available stock of a product by name."""
    cleaned = product_name.strip()
    if not cleaned:
        return {
            "found": False,
            "ambiguous": False,
            "message": "Product name cannot be empty.",
        }

    with get_connection() as conn:
        matches = _find_matching_products(conn, cleaned)

    if not matches:
        return {
            "found": False,
            "ambiguous": False,
            "message": f"Product '{product_name}' was not found.",
        }

    # If multiple distinct products match and none is an exact match, report ambiguity
    exact = [p for p in matches if p["name"].lower() == cleaned.lower()]
    if exact:
        product = exact[0]
    elif len(matches) > 1:
        return {
            "found": True,
            "ambiguous": True,
            "matches": matches,
            "message": f"Multiple products match '{product_name}'. Please clarify which one.",
        }
    else:
        product = matches[0]

    alternatives: list[dict[str, Any]] = []
    if product["stock"] <= 0 and product.get("category"):
        with get_connection() as conn:
            alt_rows = conn.execute(
                """
                SELECT id, name, category, price, stock
                FROM products
                WHERE category = ? AND id != ? AND stock > 0
                ORDER BY name
                """,
                (product["category"], product["id"]),
            ).fetchall()
            alternatives = [dict(r) for r in alt_rows]

    return {
        "found": True,
        "ambiguous": False,
        "product": product,
        "available": product["stock"] > 0,
        "alternatives": alternatives,
    }


@mcp.tool()
def check_availability(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Check whether requested quantities are available for one or more items.

    Each item should contain 'product_name' (or 'product_id') and 'quantity' (positive integer).
    """
    if not items:
        return {
            "all_available": False,
            "results": [],
            "message": "No items provided to check.",
        }

    results: list[dict[str, Any]] = []
    all_available = True

    with get_connection() as conn:
        for item in items:
            product_id = item.get("product_id")
            product_name = str(item.get("product_name", "")).strip()
            raw_qty = item.get("quantity", 1)
            try:
                quantity = int(raw_qty)
            except (TypeError, ValueError):
                quantity = 0

            if quantity <= 0:
                all_available = False
                results.append(
                    {
                        "product_name": product_name or str(product_id),
                        "requested_quantity": raw_qty,
                        "available": False,
                        "reason": "Quantity must be a positive integer.",
                    }
                )
                continue

            product: dict[str, Any] | None = None
            if product_id is not None:
                row = conn.execute(
                    "SELECT id, name, category, price, stock FROM products WHERE id = ?",
                    (product_id,),
                ).fetchone()
                if row:
                    product = dict(row)
            elif product_name:
                matches = _find_matching_products(conn, product_name)
                exact = [p for p in matches if p["name"].lower() == product_name.lower()]
                if exact:
                    product = exact[0]
                elif len(matches) == 1:
                    product = matches[0]
                elif len(matches) > 1:
                    all_available = False
                    results.append(
                        {
                            "product_name": product_name,
                            "requested_quantity": quantity,
                            "available": False,
                            "ambiguous": True,
                            "matches": matches,
                            "reason": f"Multiple products match '{product_name}'.",
                        }
                    )
                    continue

            if product is None:
                all_available = False
                results.append(
                    {
                        "product_name": product_name or str(product_id),
                        "requested_quantity": quantity,
                        "available": False,
                        "reason": f"Product '{product_name or product_id}' not found.",
                    }
                )
                continue

            in_stock = product["stock"] >= quantity
            if not in_stock:
                all_available = False

            alternatives: list[dict[str, Any]] = []
            if not in_stock and product.get("category"):
                alt_rows = conn.execute(
                    """
                    SELECT id, name, category, price, stock
                    FROM products
                    WHERE category = ? AND id != ? AND stock >= ?
                    ORDER BY name
                    """,
                    (product["category"], product["id"], quantity),
                ).fetchall()
                alternatives = [dict(r) for r in alt_rows]

            results.append(
                {
                    "product_id": product["id"],
                    "product_name": product["name"],
                    "category": product["category"],
                    "unit_price": product["price"],
                    "available_stock": product["stock"],
                    "requested_quantity": quantity,
                    "available": in_stock,
                    "shortage": max(0, quantity - product["stock"]),
                    "alternatives": alternatives,
                }
            )

    return {
        "all_available": all_available,
        "results": results,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
