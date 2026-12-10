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
        args=["-m", "servers.inventory_server"],
        cwd=str(ROOT_DIR),
    )

    async with Client(params) as client:
        tools_result = await client.list_tools()
        tool_names = sorted(t.name for t in tools_result.tools)
        print("Discovered Inventory MCP tools:", tool_names)
        assert tool_names == ["check_availability", "check_stock", "search_products"]

        # 1. Search products by category
        res_search = await client.call_tool("search_products", {"query": "Biscuits"})
        data_search = _extract_payload(res_search)
        print("search_products('Biscuits'):", json.dumps(data_search, indent=2))
        assert data_search["count"] == 2

        # 2. Check stock of out-of-stock Parle-G (should suggest Good Day alternative)
        res_parleg = await client.call_tool("check_stock", {"product_name": "Parle-G"})
        data_parleg = _extract_payload(res_parleg)
        print("check_stock('Parle-G'):", json.dumps(data_parleg, indent=2))
        assert data_parleg["found"] is True
        assert data_parleg["available"] is False
        assert len(data_parleg["alternatives"]) == 1
        assert data_parleg["alternatives"][0]["name"] == "Good Day Biscuits"

        # 3. Check stock with ambiguous query
        res_ambig = await client.call_tool("check_stock", {"product_name": "Biscuits"})
        data_ambig = _extract_payload(res_ambig)
        print("check_stock('Biscuits'):", json.dumps(data_ambig, indent=2))
        assert data_ambig["ambiguous"] is True
        assert len(data_ambig["matches"]) == 2

        # 4. Check availability for mixed cart
        res_avail = await client.call_tool(
            "check_availability",
            {
                "items": [
                    {"product_name": "Maggi", "quantity": 2},
                    {"product_name": "Parle-G Biscuits", "quantity": 2},
                ]
            },
        )
        data_avail = _extract_payload(res_avail)
        print("check_availability:", json.dumps(data_avail, indent=2))
        assert data_avail["all_available"] is False
        assert data_avail["results"][0]["available"] is True
        assert data_avail["results"][1]["available"] is False
        assert data_avail["results"][1]["shortage"] == 2

    print("ALL INVENTORY MCP TESTS PASSED!")


if __name__ == "__main__":
    asyncio.run(main())
