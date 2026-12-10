import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from database.db import DB_PATH
from mcp import Client, StdioServerParameters

ROOT_DIR = Path(__file__).resolve().parent.parent

SERVER_MODULES: dict[str, str] = {
    "inventory": "servers.inventory_server",
    "customer": "servers.customer_server",
    "billing": "servers.billing_server",
}


def extract_tool_payload(call_result: Any) -> dict[str, Any]:
    """Extract structured JSON dict from an MCP CallToolResult."""
    if getattr(call_result, "structured_content", None) is not None:
        sc = call_result.structured_content
        if isinstance(sc, dict) and "result" in sc and len(sc) == 1 and isinstance(sc["result"], dict):
            return sc["result"]
        if isinstance(sc, dict):
            return sc
    for block in getattr(call_result, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            try:
                parsed = json.loads(text)
                return parsed if isinstance(parsed, dict) else {"result": parsed}
            except json.JSONDecodeError:
                return {"text": text}
    return {}


class KiranaMCPHub:
    """Manages real MCP stdio client connections to Inventory, Customer Memory, and Billing servers."""

    def __init__(self, domains: tuple[str, ...] = ("inventory", "customer", "billing")) -> None:
        self.domains = domains
        self._stack = AsyncExitStack()
        self.clients: dict[str, Client] = {}
        self.tool_to_domain: dict[str, str] = {}
        self.ollama_tools: list[dict[str, Any]] = []

    async def __aenter__(self) -> "KiranaMCPHub":
        try:
            for domain in self.domains:
                module_name = SERVER_MODULES[domain]
                params = StdioServerParameters(
                    command=sys.executable,
                    args=["-m", module_name],
                    env={"DATABASE_PATH": str(DB_PATH)},
                    cwd=str(ROOT_DIR),
                )
                client = await self._stack.enter_async_context(Client(params))
                self.clients[domain] = client
                listed = await client.list_tools()
                for tool in listed.tools:
                    self.tool_to_domain[tool.name] = domain
                    self.ollama_tools.append(
                        {
                            "type": "function",
                            "function": {
                                "name": tool.name,
                                "description": tool.description or "",
                                "parameters": tool.input_schema,
                            },
                        }
                    )
            return self
        except Exception:
            await self._stack.aclose()
            raise

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self._stack.aclose()

    def get_ollama_tools(self, exclude: set[str] | None = None) -> list[dict[str, Any]]:
        excluded = exclude or set()
        return [t for t in self.ollama_tools if t["function"]["name"] not in excluded]

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        domain = self.tool_to_domain.get(name)
        if domain is None:
            return {"error": f"Unknown MCP tool: {name}"}
        result = await self.clients[domain].call_tool(name, arguments or {})
        payload = extract_tool_payload(result)
        if getattr(result, "is_error", False) and "error" not in payload:
            payload = {"error": payload.get("text", "MCP tool execution failed"), **payload}
        return payload


async def call_single_mcp_tool(domain: str, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Convenience helper to execute a single MCP tool call against one server domain."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", SERVER_MODULES[domain]],
        env={"DATABASE_PATH": str(DB_PATH)},
        cwd=str(ROOT_DIR),
    )
    async with Client(params) as client:
        result = await client.call_tool(tool_name, arguments or {})
        return extract_tool_payload(result)
