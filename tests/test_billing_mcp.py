import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import DB_PATH, get_connection


def _extract_payload(call_result) -> dict:
    if call_result.structured_content is not None:
        sc = call_result.structured_content
        if isinstance(sc, dict) and "result" in sc and len(sc) == 1:
            return sc["result"]
        return sc
    for block in call_result.content:
        if hasattr(block, "text"):
            return json.loads(block.text)
    return {}


async def main() -> None:
    # Snapshot initial DB values so test restores stock & balances cleanly
    with get_connection() as conn:
        orig_rice = conn.execute("SELECT stock FROM products WHERE name = 'Rice 1kg'").fetchone()["stock"]
        orig_milk = conn.execute("SELECT stock FROM products WHERE name = 'Milk 1L'").fetchone()["stock"]
        orig_cust_pts = conn.execute(
            "SELECT points FROM reward_accounts WHERE owner_type='CUSTOMER' AND owner_id='C001'"
        ).fetchone()["points"]
        orig_shop_pts = conn.execute(
            "SELECT points FROM reward_accounts WHERE owner_type='SHOPKEEPER' AND owner_id='S001'"
        ).fetchone()["points"]

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "servers.billing_server"],
        cwd=str(ROOT_DIR),
        env={"DATABASE_PATH": str(DB_PATH), "WHATSAPP_MODE": "demo"},
    )

    created_order_id = None
    try:
        async with Client(params) as client:
            tools_result = await client.list_tools()
            tool_names = sorted(t.name for t in tools_result.tools)
            print("Discovered Billing MCP tools:", tool_names)
            assert tool_names == [
                "accept_order",
                "calculate_order_total",
                "confirm_order",
                "create_pending_order",
                "get_order_status",
                "get_shopkeeper_rewards",
                "redeem_points",
                "reject_order",
            ]

            # 1. Calculate total (2x Rice 1kg = 130, 1x Milk 1L = 32 -> 162)
            calc = _extract_payload(
                await client.call_tool(
                    "calculate_order_total",
                    {
                        "customer_id": "C001",
                        "items": [
                            {"product_name": "Rice 1kg", "quantity": 2},
                            {"product_name": "Milk 1L", "quantity": 1},
                        ],
                    },
                )
            )
            print("calculate_order_total:", json.dumps(calc, indent=2))
            assert calc["valid"] is True
            assert calc["subtotal"] == 162.0

            # 2. Prevent negative stock on calculation
            over = _extract_payload(
                await client.call_tool(
                    "calculate_order_total",
                    {"customer_id": "C001", "items": [{"product_name": "Sugar 1kg", "quantity": 999}]},
                )
            )
            assert over["valid"] is False

            # 3. Create pending order (should NOT deduct stock)
            pending = _extract_payload(
                await client.call_tool(
                    "create_pending_order",
                    {
                        "customer_id": "C001",
                        "items": [
                            {"product_name": "Rice 1kg", "quantity": 2},
                            {"product_name": "Milk 1L", "quantity": 1},
                        ],
                    },
                )
            )
            assert pending["created"] is True
            created_order_id = pending["order"]["id"]
            assert pending["order"]["status"] == "PENDING"

            with get_connection() as conn:
                rice_now = conn.execute("SELECT stock FROM products WHERE name='Rice 1kg'").fetchone()["stock"]
                assert rice_now == orig_rice  # stock untouched before approval!

            # 4. Refuse confirmation without explicit customer_approved=True
            unapproved = _extract_payload(
                await client.call_tool("confirm_order", {"order_id": created_order_id, "customer_approved": False})
            )
            assert unapproved["approved"] is False

            # 5. Redeem 100 points for ₹10 discount (162 -> 152)
            redeemed = _extract_payload(
                await client.call_tool(
                    "redeem_points", {"order_id": created_order_id, "points_to_redeem": 100}
                )
            )
            print("redeem_points:", json.dumps(redeemed, indent=2))
            assert redeemed["redeemed"] is True
            assert redeemed["order"]["total"] == 152.0
            assert redeemed["remaining_customer_points"] == orig_cust_pts - 100

            # 6. Prevent duplicate redemption on same order
            dup_redeem = _extract_payload(
                await client.call_tool(
                    "redeem_points", {"order_id": created_order_id, "points_to_redeem": 100}
                )
            )
            assert dup_redeem["redeemed"] is False

            # 7. Customer approval waits for the shopkeeper without finalizing stock or rewards.
            approved = _extract_payload(
                await client.call_tool(
                    "confirm_order", {"order_id": created_order_id, "customer_approved": True}
                )
            )
            print("confirm_order:", json.dumps(approved, indent=2))
            assert approved["approved"] is True
            assert approved["order"]["status"] == "AWAITING_SHOPKEEPER"
            with get_connection() as conn:
                assert conn.execute(
                    "SELECT stock FROM products WHERE name='Rice 1kg'"
                ).fetchone()["stock"] == orig_rice
                assert conn.execute(
                    "SELECT stock FROM products WHERE name='Milk 1L'"
                ).fetchone()["stock"] == orig_milk
                assert conn.execute(
                    "SELECT points FROM reward_accounts WHERE owner_type='CUSTOMER' AND owner_id='C001'"
                ).fetchone()["points"] == orig_cust_pts - 100
                assert conn.execute(
                    "SELECT points FROM reward_accounts WHERE owner_type='SHOPKEEPER' AND owner_id='S001'"
                ).fetchone()["points"] == orig_shop_pts

            # 8. Repeated customer approval is idempotent.
            dup_approval = _extract_payload(
                await client.call_tool(
                    "confirm_order", {"order_id": created_order_id, "customer_approved": True}
                )
            )
            assert dup_approval["approved"] is True
            assert dup_approval.get("duplicate") is True

            # 9. Shopkeeper acceptance finalizes exactly once.
            accepted = _extract_payload(
                await client.call_tool("accept_order", {"order_id": created_order_id})
            )
            assert accepted["accepted"] is True
            assert accepted["order"]["status"] == "CONFIRMED"
            assert accepted["kiranacircle_rewards"]["customer_points_earned"] == 5
            assert accepted["kiranacircle_rewards"]["customer_total_points"] == orig_cust_pts - 100 + 5
            assert accepted["kiranacircle_rewards"]["shopkeeper_points_earned"] == 1
            assert accepted["kiranacircle_rewards"]["shopkeeper_total_points"] == orig_shop_pts + 1
            assert accepted["whatsapp_notification"] == {
                "status": "simulated",
                "simulated": True,
            }

            dup_acceptance = _extract_payload(
                await client.call_tool("accept_order", {"order_id": created_order_id})
            )
            assert dup_acceptance["accepted"] is False
            assert dup_acceptance.get("duplicate") is True

            # 10. Verify stock was deducted atomically once.
            with get_connection() as conn:
                rice_after = conn.execute("SELECT stock FROM products WHERE name='Rice 1kg'").fetchone()["stock"]
                milk_after = conn.execute("SELECT stock FROM products WHERE name='Milk 1L'").fetchone()["stock"]
                assert rice_after == orig_rice - 2
                assert milk_after == orig_milk - 1

            shop = _extract_payload(await client.call_tool("get_shopkeeper_rewards", {}))
            print("get_shopkeeper_rewards:", json.dumps(shop, indent=2))
            assert shop["business_points"] == orig_shop_pts + 1

        print("ALL BILLING MCP TESTS PASSED!")
    finally:
        # Clean up test order so database returns to pristine seeded state
        if created_order_id:
            with get_connection() as conn:
                conn.execute(
                    "DELETE FROM whatsapp_notifications WHERE order_id = ?",
                    (created_order_id,),
                )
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
    asyncio.run(main())
