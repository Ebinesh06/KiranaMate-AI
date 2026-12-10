import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT_DIR = Path(__file__).resolve().parent.parent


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
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "servers.customer_server"],
        cwd=str(ROOT_DIR),
    )

    async with Client(params) as client:
        tools_result = await client.list_tools()
        tool_names = sorted(t.name for t in tools_result.tools)
        print("Discovered Customer Memory MCP tools:", tool_names)
        assert tool_names == [
            "get_customer_details",
            "get_previous_products",
            "get_purchase_history",
            "get_reward_balance",
        ]

        details = _extract_payload(
            await client.call_tool("get_customer_details", {"customer_id": "C001"})
        )
        print("get_customer_details:", json.dumps(details, indent=2))
        assert details["found"] is True
        assert details["customer"]["name"] == "Rahul"
        assert details["reward_points"] >= 100

        history = _extract_payload(
            await client.call_tool("get_purchase_history", {"customer_id": "C001"})
        )
        print("get_purchase_history:", json.dumps(history, indent=2))
        assert history["found"] is True
        assert history["count"] >= 2

        prev_biscuit = _extract_payload(
            await client.call_tool(
                "get_previous_products", {"customer_id": "C001", "query": "biscuit"}
            )
        )
        print("get_previous_products('biscuit'):", json.dumps(prev_biscuit, indent=2))
        assert prev_biscuit["count"] >= 1
        assert prev_biscuit["most_recent_match"]["product_name"] == "Parle-G Biscuits"

        rewards = _extract_payload(
            await client.call_tool("get_reward_balance", {"customer_id": "C001"})
        )
        print("get_reward_balance:", json.dumps(rewards, indent=2))
        assert rewards["can_redeem"] is True
        assert rewards["points"] >= 100

    print("ALL CUSTOMER MEMORY MCP TESTS PASSED!")


if __name__ == "__main__":
    asyncio.run(main())
