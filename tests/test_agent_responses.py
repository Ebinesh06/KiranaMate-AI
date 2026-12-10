import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from services import agent


def _response(content="", tool_calls=None, done_reason="stop"):
    return SimpleNamespace(
        message=SimpleNamespace(
            content=content,
            thinking="",
            tool_calls=tool_calls or [],
        ),
        done_reason=done_reason,
    )


def _tool_call(name, arguments):
    return SimpleNamespace(
        function=SimpleNamespace(name=name, arguments=arguments)
    )


class FakeMCPHub:
    def __init__(self, results=None):
        self.tool_to_domain = {
            "search_products": "inventory",
            "check_availability": "inventory",
            "create_pending_order": "billing",
        }
        self.results = results or {}
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    def get_ollama_tools(self, exclude=None):
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": "",
                    "parameters": {"type": "object"},
                },
            }
            for name in self.tool_to_domain
            if not exclude or name not in exclude
        ]

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        result = self.results.get(name, {})
        if isinstance(result, Exception):
            raise result
        return result


class OrderAgentResponseTests(IsolatedAsyncioTestCase):
    async def _run_agent(self, responses, hub, **kwargs):
        chat = AsyncMock(side_effect=responses)
        client = SimpleNamespace(chat=chat)
        with (
            patch.dict("os.environ", {"AI_PROVIDER": "ollama"}),
            patch.object(agent.ollama, "AsyncClient", return_value=client),
            patch.object(agent, "KiranaMCPHub", return_value=hub),
        ):
            result = await agent.run_order_agent(
                "Bhaiya, 2 Maggi aur ek litre doodh chahiye.",
                **kwargs,
            )
        return result, chat

    async def test_empty_model_response_returns_nonempty_error_fallback(self):
        hub = FakeMCPHub()
        result, _ = await self._run_agent(
            [_response("<think>internal reasoning only</think>")],
            hub,
        )

        self.assertEqual(result["status"], "error")
        self.assertTrue(result["reply"].strip())
        self.assertFalse(result["needs_approval"])
        self.assertEqual(result["mcp_tool_count"], 0)

    async def test_successful_tool_call_result_is_returned_to_model(self):
        hub = FakeMCPHub(
            {
                "search_products": {
                    "query": "Maggi",
                    "count": 1,
                    "products": [{"id": 1, "name": "Maggi"}],
                }
            }
        )
        result, chat = await self._run_agent(
            [
                _response(
                    tool_calls=[
                        _tool_call("search_products", {"query": "Maggi"})
                    ]
                ),
                _response("Maggi is available."),
            ],
            hub,
        )

        self.assertEqual(result["status"], "responded")
        self.assertEqual(result["reply"], "Maggi is available.")
        self.assertEqual(result["mcp_tool_count"], 1)
        self.assertEqual(hub.calls[0][0], "search_products")
        second_messages = chat.await_args_list[1].kwargs["messages"]
        self.assertTrue(any(message["role"] == "tool" for message in second_messages))

    async def test_failed_tool_result_is_passed_back_to_model(self):
        hub = FakeMCPHub(
            {"search_products": {"error": "inventory server unavailable"}}
        )
        result, chat = await self._run_agent(
            [
                _response(
                    tool_calls=[
                        _tool_call("search_products", {"query": "Maggi"})
                    ]
                ),
                _response("I couldn't check availability. Please try again."),
            ],
            hub,
        )

        self.assertEqual(result["status"], "responded")
        self.assertTrue(result["mcp_tools_used"][0]["result"]["error"])
        tool_messages = [
            message
            for message in chat.await_args_list[1].kwargs["messages"]
            if message["role"] == "tool"
        ]
        self.assertIn("inventory server unavailable", tool_messages[-1]["content"])

    async def test_mcp_exception_becomes_a_tool_error(self):
        hub = FakeMCPHub(
            {"search_products": RuntimeError("MCP transport disconnected")}
        )
        with self.assertLogs(agent.logger, level="ERROR"):
            result, _ = await self._run_agent(
                [
                    _response(
                        tool_calls=[
                            _tool_call("search_products", {"query": "Maggi"})
                        ]
                    ),
                    _response("The inventory lookup failed. Please try again."),
                ],
                hub,
            )

        self.assertEqual(result["status"], "responded")
        self.assertEqual(
            result["mcp_tools_used"][0]["result"],
            {"error": "MCP tool execution failed (RuntimeError)."},
        )

    async def test_normal_order_completion_stays_pending_for_customer_approval(self):
        pending_order = {
            "id": "TEST-ORDER",
            "status": "PENDING",
            "total": 40.0,
            "items": [],
        }
        hub = FakeMCPHub(
            {
                "check_availability": {
                    "all_available": True,
                    "results": [],
                },
                "create_pending_order": {
                    "created": True,
                    "order": pending_order,
                },
            }
        )
        result, _ = await self._run_agent(
            [
                _response(
                    tool_calls=[
                        _tool_call(
                            "check_availability",
                            {"items": [{"product_name": "Maggi", "quantity": 2}]},
                        )
                    ]
                ),
                _response(
                    tool_calls=[
                        _tool_call(
                            "create_pending_order",
                            {
                                "items": [
                                    {"product_name": "Maggi", "quantity": 2}
                                ]
                            },
                        )
                    ]
                ),
                _response("Your draft bill is ready for approval."),
            ],
            hub,
        )

        self.assertEqual(result["status"], "awaiting_approval")
        self.assertTrue(result["needs_approval"])
        self.assertEqual(result["order_id"], "TEST-ORDER")
        self.assertEqual(
            [name for name, _ in hub.calls],
            ["check_availability", "create_pending_order"],
        )
        self.assertNotIn("confirm_order", [name for name, _ in hub.calls])

    async def test_truncated_response_does_not_expose_partial_completion(self):
        hub = FakeMCPHub()
        result, _ = await self._run_agent(
            [_response("Partial model reasoning", done_reason="length")],
            hub,
        )

        self.assertEqual(result["status"], "error")
        self.assertTrue(result["reply"].strip())
        self.assertNotEqual(result["reply"], "Partial model reasoning")


if __name__ == "__main__":
    import unittest

    unittest.main()
