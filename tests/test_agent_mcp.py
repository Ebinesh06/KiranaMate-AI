import asyncio
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import get_connection
from services.agent import run_order_agent


async def main() -> None:
    print("=== Test 1: Hinglish + 'pichli baar wala biscuit' (out of stock -> alternative) ===")
    res1 = await run_order_agent(
        "Bhaiya pichli baar wala biscuit 2 packet aur 2 Maggi dena",
        customer_id="C001",
    )
    print("Status:", res1["status"])
    print("Tool count:", res1["mcp_tool_count"])
    print("Tools used:", [(t["server"], t["tool"], t["arguments"]) for t in res1["mcp_tools_used"]])
    print("Reply:", res1["reply"])
    assert res1["mcp_tool_count"] >= 2
    used_tools = {t["tool"] for t in res1["mcp_tools_used"]}
    assert "get_previous_products" in used_tools or "get_purchase_history" in used_tools

    print("\n=== Test 2: Clear Hinglish order -> creates PENDING bill without confirming ===")
    res2 = await run_order_agent(
        "Haan bhaiya, 2 packet Good Day Biscuits, 2 Maggi aur 1 kilo chawal ka bill bana do",
        customer_id="C001",
    )
    print("Status:", res2["status"])
    print("Order ID:", res2["order_id"])
    print("Tool count:", res2["mcp_tool_count"])
    print("Tools used:", [(t["server"], t["tool"], t["arguments"]) for t in res2["mcp_tools_used"]])
    print("Pending order:", json.dumps(res2["pending_order"], indent=2))
    print("Reply:", res2["reply"])

    # Clean up any pending order created by test
    if res2["order_id"]:
        with get_connection() as conn:
            conn.execute("DELETE FROM order_items WHERE order_id = ?", (res2["order_id"],))
            conn.execute("DELETE FROM orders WHERE id = ?", (res2["order_id"],))

    assert res2["mcp_tool_count"] >= 1
    assert res2["pending_order"] is not None
    assert res2["pending_order"]["status"] == "PENDING"
    print("\nALL AGENT + MCP TESTS PASSED!")


if __name__ == "__main__":
    asyncio.run(main())
