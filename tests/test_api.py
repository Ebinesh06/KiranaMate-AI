import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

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
    notifier_patch = patch(
        "main.notify_confirmed_order",
        new=AsyncMock(return_value={"status": "simulated", "simulated": True}),
    )
    notifier_patch.start()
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

            # 11. Confirm order with explicit approval
            r_confirm = await client.post(
                f"/api/order/{created_order_id}/confirm",
                json={"customer_approved": True},
            )
            assert r_confirm.status_code == 200, r_confirm.text
            conf_data = r_confirm.json()
            assert conf_data["confirmed"] is True
            assert conf_data["order"]["status"] == "CONFIRMED"
            assert conf_data["kiranacircle_rewards"]["customer_points_earned"] == 5
            assert conf_data["kiranacircle_rewards"]["shopkeeper_points_earned"] == 1
            assert conf_data["whatsapp_notification"] == {"status": "simulated", "simulated": True}

            r_dup_confirm = await client.post(
                f"/api/order/{created_order_id}/confirm",
                json={"customer_approved": True},
            )
            assert r_dup_confirm.status_code == 409
            print("PASS POST /api/order/{order_id}/confirm + duplicate guard")

        print("ALL FASTAPI ENDPOINT TESTS PASSED!")
    finally:
        notifier_patch.stop()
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


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), timeout=60.0))
