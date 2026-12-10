import asyncio
import sys
from pathlib import Path

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import get_connection
from main import app
from services.agent import get_active_ai_config


async def main() -> None:
    with get_connection() as conn:
        orig_rice = conn.execute("SELECT stock FROM products WHERE name = 'Rice 1kg'").fetchone()["stock"]
        orig_milk = conn.execute("SELECT stock FROM products WHERE name = 'Milk 1L'").fetchone()["stock"]
        orig_cust_pts = conn.execute(
            "SELECT points FROM reward_accounts WHERE owner_type='CUSTOMER' AND owner_id='C001'"
        ).fetchone()["points"]
        orig_shop_pts = conn.execute(
            "SELECT points FROM reward_accounts WHERE owner_type='SHOPKEEPER' AND owner_id='S001'"
        ).fetchone()["points"]

    created_order_id = None
    created_product_id = None
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Health
            r = await client.get("/api/health")
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "ok"
            provider, model = get_active_ai_config()
            assert r.json()["ai_provider"] == provider
            assert r.json()["ai_model"] == model
            print("PASS GET /api/health")

            # 2. CORS check for http://localhost:5173
            r_cors = await client.options(
                "/api/inventory",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert r_cors.status_code == 200
            assert r_cors.headers.get("access-control-allow-origin") == "http://localhost:5173"
            print("PASS CORS localhost:5173")

            # 3. Inventory
            r_inv = await client.get("/api/inventory")
            assert r_inv.status_code == 200, r_inv.text
            assert r_inv.json()["count"] == 6
            r_inv_q = await client.get("/api/inventory?query=Biscuits")
            assert r_inv_q.status_code == 200
            assert r_inv_q.json()["count"] == 2
            print("PASS GET /api/inventory")

            r_product = await client.post(
                "/api/inventory",
                json={
                    "name": "API Test Product",
                    "category": "Snacks",
                    "price": 12.5,
                    "stock": 7,
                },
            )
            assert r_product.status_code == 201, r_product.text
            created_product = r_product.json()["product"]
            created_product_id = created_product["id"]
            assert created_product["name"] == "API Test Product"
            assert created_product["stock"] == 7

            r_duplicate_product = await client.post(
                "/api/inventory",
                json={
                    "name": "API Test Product",
                    "category": "Snacks",
                    "price": 12.5,
                    "stock": 7,
                },
            )
            assert r_duplicate_product.status_code == 409
            r_invalid_product = await client.post(
                "/api/inventory",
                json={
                    "name": "Invalid Product",
                    "category": "Snacks",
                    "price": 0,
                    "stock": -1,
                },
            )
            assert r_invalid_product.status_code == 422
            r_new_inventory = await client.get("/api/inventory?query=API%20Test%20Product")
            assert r_new_inventory.status_code == 200
            assert r_new_inventory.json()["products"][0]["id"] == created_product_id
            with get_connection() as conn:
                persisted_product = conn.execute(
                    "SELECT name, category, price, stock FROM products WHERE id = ?",
                    (created_product_id,),
                ).fetchone()
                assert tuple(persisted_product) == ("API Test Product", "Snacks", 12.5, 7)
            print("PASS POST /api/inventory persists products for customer inventory")

            # 4. Customer memory + Shopkeeper rewards
            r_cust = await client.get("/api/customers/C001")
            assert r_cust.status_code == 200, r_cust.text
            cust_data = r_cust.json()
            assert cust_data["customer"]["name"] == "Rahul"
            assert cust_data["reward_points"] == orig_cust_pts
            assert len(cust_data["purchase_history"]) >= 2
            assert cust_data["shopkeeper_rewards"]["business_points"] == orig_shop_pts

            r_cust_404 = await client.get("/api/customers/C999")
            assert r_cust_404.status_code == 404
            print("PASS GET /api/customers/{customer_id}")

            # 5. Shopkeeper rewards endpoint
            r_shop = await client.get("/api/shopkeeper/rewards")
            assert r_shop.status_code == 200
            assert r_shop.json()["business_points"] == orig_shop_pts
            print("PASS GET /api/shopkeeper/rewards")

            # 6. POST /api/order (empty validation)
            r_bad = await client.post("/api/order", json={"customer_id": "C001"})
            assert r_bad.status_code == 400

            # 7. POST /api/order (structured items -> PENDING bill via Billing MCP)
            r_order = await client.post(
                "/api/order",
                json={
                    "customer_id": "C001",
                    "items": [
                        {"product_name": "Rice 1kg", "quantity": 2},
                        {"product_name": "Milk 1L", "quantity": 1},
                    ],
                },
            )
            assert r_order.status_code == 200, r_order.text
            order_data = r_order.json()
            assert order_data["status"] == "awaiting_approval"
            assert order_data["needs_approval"] is True
            created_order_id = order_data["order_id"]
            assert order_data["pending_order"]["total"] == 162.0
            print("PASS POST /api/order (pending bill):", created_order_id)

            r_shopkeeper_orders = await client.get("/api/shopkeeper/orders")
            assert r_shopkeeper_orders.status_code == 200, r_shopkeeper_orders.text
            shopkeeper_orders = r_shopkeeper_orders.json()
            live_order = next(
                item for item in shopkeeper_orders["orders"] if item["id"] == created_order_id
            )
            assert live_order["customer_id"] == "C001"
            assert live_order["customer_name"] == "Rahul"
            assert live_order["total"] == 162.0
            assert live_order["status"] == "PENDING"
            assert any(
                item["product_name"] == "Rice 1kg" and item["quantity"] == 2
                for item in live_order["items"]
            )
            print("PASS GET /api/shopkeeper/orders includes the created customer order")

            # 8. GET /api/order/{order_id}
            r_get_order = await client.get(f"/api/order/{created_order_id}")
            assert r_get_order.status_code == 200
            assert r_get_order.json()["order"]["status"] == "PENDING"
            print("PASS GET /api/order/{order_id}")

            # 9. Confirm rejected without explicit approval
            r_unapproved = await client.post(
                f"/api/order/{created_order_id}/confirm",
                json={"customer_approved": False},
            )
            assert r_unapproved.status_code == 400
            print("PASS POST /api/order/{order_id}/confirm rejects unapproved")

            # 10. Redeem points (100 pts = ₹10 discount)
            r_redeem = await client.post(
                f"/api/order/{created_order_id}/redeem",
                json={"points_to_redeem": 100},
            )
            assert r_redeem.status_code == 200, r_redeem.text
            assert r_redeem.json()["order"]["total"] == 152.0
            assert r_redeem.json()["remaining_customer_points"] == orig_cust_pts - 100

            r_dup_redeem = await client.post(
                f"/api/order/{created_order_id}/redeem",
                json={"points_to_redeem": 100},
            )
            assert r_dup_redeem.status_code == 400
            print("PASS POST /api/order/{order_id}/redeem + duplicate guard")

            # 11. Customer approval waits for the shopkeeper; no stock or rewards are finalized.
            r_confirm = await client.post(
                f"/api/order/{created_order_id}/confirm",
                json={"customer_approved": True},
            )
            assert r_confirm.status_code == 200, r_confirm.text
            conf_data = r_confirm.json()
            assert conf_data["approved"] is True
            assert conf_data["confirmed"] is False
            assert conf_data["status"] == "awaiting_shopkeeper"
            assert conf_data["order"]["status"] == "AWAITING_SHOPKEEPER"

            with get_connection() as conn:
                assert conn.execute(
                    "SELECT stock FROM products WHERE name = 'Rice 1kg'"
                ).fetchone()["stock"] == orig_rice
                assert conn.execute(
                    "SELECT stock FROM products WHERE name = 'Milk 1L'"
                ).fetchone()["stock"] == orig_milk
                assert conn.execute(
                    "SELECT points FROM reward_accounts WHERE owner_type='CUSTOMER' AND owner_id='C001'"
                ).fetchone()["points"] == orig_cust_pts - 100
                assert conn.execute(
                    "SELECT points FROM reward_accounts WHERE owner_type='SHOPKEEPER' AND owner_id='S001'"
                ).fetchone()["points"] == orig_shop_pts

            r_dup_confirm = await client.post(
                f"/api/order/{created_order_id}/confirm",
                json={"customer_approved": True},
            )
            assert r_dup_confirm.status_code == 200
            assert r_dup_confirm.json()["duplicate"] is True
            print("PASS POST /api/order/{order_id}/confirm + idempotent approval")

        print("ALL FASTAPI ENDPOINT TESTS PASSED!")
    finally:
        if created_order_id:
            with get_connection() as conn:
                conn.execute("DELETE FROM reward_transactions WHERE order_id = ?", (created_order_id,))
                conn.execute("DELETE FROM order_items WHERE order_id = ?", (created_order_id,))
                conn.execute("DELETE FROM orders WHERE id = ?", (created_order_id,))
                conn.execute("UPDATE products SET stock = ? WHERE name = 'Rice 1kg'", (orig_rice,))
                conn.execute("UPDATE products SET stock = ? WHERE name = 'Milk 1L'", (orig_milk,))
                conn.execute(
                    "UPDATE reward_accounts SET points = ? WHERE owner_type='CUSTOMER' AND owner_id='C001'",
                    (orig_cust_pts,),
                )
                conn.execute(
                    "UPDATE reward_accounts SET points = ? WHERE owner_type='SHOPKEEPER' AND owner_id='S001'",
                    (orig_shop_pts,),
                )
        if created_product_id:
            with get_connection() as conn:
                conn.execute("DELETE FROM products WHERE id = ?", (created_product_id,))


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), timeout=60.0))
