import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from google.genai.errors import ServerError

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from services import agent
from main import health


TEST_API_KEY = "unit-test-key-not-a-real-credential"


def _text_part(text):
    return SimpleNamespace(text=text, function_call=None)


def _function_call_part(name, args):
    return SimpleNamespace(
        text=None,
        function_call=SimpleNamespace(name=name, args=args),
    )


def _gemini_response(*parts, finish_reason=None):
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(role="model", parts=list(parts)),
                finish_reason=finish_reason,
            )
        ]
    )


class FakeMCPHub:
    def __init__(self, results=None):
        self.tool_to_domain = {
            "search_products": "inventory",
            "check_availability": "inventory",
            "create_pending_order": "billing",
            "confirm_order": "billing",
            "accept_order": "billing",
            "reject_order": "billing",
        }
        self.results = results or {}
        self.calls = []
        self.excluded_tools = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    def get_ollama_tools(self, exclude=None):
        self.excluded_tools = exclude
        generic_items = {
            "type": "array",
            "items": {"type": "object", "additionalProperties": True},
        }
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "search_products",
                    "description": "Search inventory by product name.",
                    "parameters": {
                        "type": "object",
                        "title": "SearchArguments",
                        "properties": {
                            "query": {"type": "string", "default": ""},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "check_availability",
                    "description": "Check item quantities against stock.",
                    "parameters": {
                        "type": "object",
                        "properties": {"items": generic_items},
                        "required": ["items"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "create_pending_order",
                    "description": "Create a pending draft requiring approval.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_id": {"type": "string"},
                            "items": generic_items,
                        },
                        "required": ["customer_id", "items"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "confirm_order",
                    "description": "Confirm an order.",
                    "parameters": {
                        "type": "object",
                        "properties": {"order_id": {"type": "string"}},
                        "required": ["order_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "accept_order",
                    "description": "Accept an order.",
                    "parameters": {
                        "type": "object",
                        "properties": {"order_id": {"type": "string"}},
                        "required": ["order_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "reject_order",
                    "description": "Reject an order.",
                    "parameters": {
                        "type": "object",
                        "properties": {"order_id": {"type": "string"}},
                        "required": ["order_id"],
                    },
                },
            },
        ]
        return [
            tool
            for tool in tools
            if not exclude or tool["function"]["name"] not in exclude
        ]

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return self.results.get(name, {})


class GeminiAgentTests(IsolatedAsyncioTestCase):
    def _client(self, responses=None, error=None):
        generate_content = AsyncMock(
            side_effect=error if error is not None else responses
        )
        async_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content),
            aclose=AsyncMock(),
        )
        return SimpleNamespace(aio=async_client), generate_content

    async def _run_gemini(self, responses=None, results=None, error=None):
        hub = FakeMCPHub(results)
        client, generate_content = self._client(responses, error)
        environment = {
            "AI_PROVIDER": "gemini",
            "GEMINI_API_KEY": TEST_API_KEY,
            "GEMINI_MODEL": "gemini-test-model",
        }
        with (
            patch.dict(os.environ, environment),
            patch.object(agent.genai, "Client", return_value=client) as client_factory,
            patch.object(agent, "KiranaMCPHub", return_value=hub),
        ):
            result = await agent.run_order_agent(
                "Bhaiya, 2 Maggi aur ek litre doodh chahiye."
            )
        client_factory.assert_called_once_with(api_key=TEST_API_KEY)
        return result, hub, generate_content, client.aio

    async def test_gemini_text_response(self):
        result, _, generate_content, async_client = await self._run_gemini(
            responses=[_gemini_response(_text_part("How can I help?"))]
        )

        self.assertEqual(result["status"], "responded")
        self.assertEqual(result["reply"], "How can I help?")
        self.assertEqual(result["ai_model"], "gemini-test-model")
        self.assertEqual(generate_content.await_count, 1)
        async_client.aclose.assert_awaited_once()

    async def test_function_call_and_mcp_result_are_returned_to_gemini(self):
        result, hub, generate_content, _ = await self._run_gemini(
            responses=[
                _gemini_response(
                    _function_call_part("search_products", {"query": "Maggi"})
                ),
                _gemini_response(_text_part("Maggi is available.")),
            ],
            results={
                "search_products": {
                    "query": "Maggi",
                    "count": 1,
                    "products": [{"id": 1, "name": "Maggi"}],
                }
            },
        )

        self.assertEqual(result["reply"], "Maggi is available.")
        self.assertEqual(hub.calls, [("search_products", {"query": "Maggi"})])
        next_contents = generate_content.await_args_list[1].kwargs["contents"]
        response_parts = getattr(next_contents[-1], "parts", [])
        function_response = response_parts[0].function_response
        self.assertEqual(function_response.name, "search_products")
        self.assertEqual(function_response.response["count"], 1)

    async def test_sequential_tool_calls_and_customer_approval_guard(self):
        pending_order = {
            "id": "TEST-ORDER",
            "status": "PENDING",
            "total": 40.0,
            "items": [],
        }
        result, hub, generate_content, _ = await self._run_gemini(
            responses=[
                _gemini_response(
                    _function_call_part(
                        "check_availability",
                        {"items": [{"product_name": "Maggi", "quantity": 2}]},
                    )
                ),
                _gemini_response(
                    _function_call_part(
                        "create_pending_order",
                        {
                            "items": [
                                {"product_name": "Maggi", "quantity": 2}
                            ]
                        },
                    )
                ),
                _gemini_response(
                    _function_call_part("confirm_order", {"order_id": "TEST-ORDER"})
                ),
                _gemini_response(
                    _text_part("Your draft bill is ready for approval.")
                ),
            ],
            results={
                "check_availability": {
                    "all_available": True,
                    "results": [],
                },
                "create_pending_order": {
                    "created": True,
                    "order": pending_order,
                },
            },
        )

        self.assertEqual(result["status"], "awaiting_approval")
        self.assertTrue(result["needs_approval"])
        self.assertEqual(result["order_id"], "TEST-ORDER")
        first_call = generate_content.await_args_list[0]
        declarations = first_call.kwargs["config"].tools[0].function_declarations
        self.assertNotIn(
            "confirm_order",
            [declaration.name for declaration in declarations],
        )
        self.assertNotIn("accept_order", [declaration.name for declaration in declarations])
        self.assertNotIn("reject_order", [declaration.name for declaration in declarations])
        self.assertEqual(
            [name for name, _ in hub.calls],
            ["check_availability", "create_pending_order"],
        )
        self.assertEqual(hub.calls[1][1]["customer_id"], "C001")
        self.assertEqual(generate_content.await_count, 4)
        confirmation_message = generate_content.await_args_list[3].kwargs["contents"][-1]
        confirmation_response = confirmation_message.parts[0].function_response
        self.assertEqual(confirmation_response.name, "confirm_order")
        self.assertIn(
            "explicit customer approval",
            confirmation_response.response["error"],
        )

    async def test_empty_response_returns_fallback(self):
        result, _, _, _ = await self._run_gemini(
            responses=[_gemini_response()]
        )

        self.assertEqual(result["status"], "error")
        self.assertTrue(result["reply"].strip())
        self.assertFalse(result["needs_approval"])

    async def test_api_error_is_sanitized_and_does_not_log_api_key(self):
        with self.assertLogs(agent.logger, level="ERROR") as captured:
            with self.assertRaisesRegex(RuntimeError, "Gemini API request failed"):
                await self._run_gemini(error=RuntimeError(TEST_API_KEY))

        self.assertTrue(all(TEST_API_KEY not in entry for entry in captured.output))

    async def test_gemini_request_retries_503_then_succeeds(self):
        response = _gemini_response(_text_part("Recovered."))
        generate_content = AsyncMock(
            side_effect=[
                ServerError(503, {"error": {"message": TEST_API_KEY}}),
                response,
            ]
        )
        async_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        )

        with (
            patch.object(agent.asyncio, "sleep", new_callable=AsyncMock) as sleep,
            patch.object(agent.random, "uniform", return_value=0.05),
            self.assertLogs(agent.logger, level="WARNING") as captured,
        ):
            result = await agent._generate_gemini_content(
                async_client,
                "gemini-test-model",
                [],
                agent.types.GenerateContentConfig(),
                1,
            )

        self.assertIs(result, response)
        self.assertEqual(generate_content.await_count, 2)
        sleep.assert_awaited_once_with(0.3)
        self.assertIn("attempt=2/3", captured.output[0])
        self.assertNotIn(TEST_API_KEY, "\n".join(captured.output))

    async def test_gemini_request_stops_after_three_503_attempts(self):
        generate_content = AsyncMock(
            side_effect=[
                ServerError(503, {"error": {"message": "high demand"}})
                for _ in range(3)
            ]
        )
        async_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        )

        with (
            patch.object(agent.asyncio, "sleep", new_callable=AsyncMock) as sleep,
            patch.object(agent.random, "uniform", return_value=0.05),
            self.assertLogs(agent.logger, level="WARNING") as captured,
        ):
            with self.assertRaises(ServerError):
                await agent._generate_gemini_content(
                    async_client,
                    "gemini-test-model",
                    [],
                    agent.types.GenerateContentConfig(),
                    1,
                )

        self.assertEqual(generate_content.await_count, 3)
        self.assertEqual(
            [call.args[0] for call in sleep.await_args_list],
            [0.3, 0.55],
        )
        self.assertEqual(len(captured.output), 2)
        self.assertIn("attempt=2/3", captured.output[0])
        self.assertIn("attempt=3/3", captured.output[1])

    async def test_gemini_request_does_not_retry_non_503_api_errors(self):
        error = ServerError(429, {"error": {"message": "quota exceeded"}})
        generate_content = AsyncMock(
            side_effect=[error, _gemini_response(_text_part("Unexpected retry."))]
        )
        async_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        )
        sleep = AsyncMock()

        with (
            patch.object(agent.asyncio, "sleep", sleep),
            self.assertRaises(ServerError),
        ):
            await agent._generate_gemini_content(
                async_client,
                "gemini-test-model",
                [],
                agent.types.GenerateContentConfig(),
                1,
            )

        self.assertEqual(generate_content.await_count, 1)
        sleep.assert_not_awaited()

    async def test_sdk_server_error_logs_status_and_redacted_provider_message(self):
        error = ServerError(
            503,
            {"error": {"message": f"Temporary outage; key={TEST_API_KEY}"}},
        )

        with (
            self.assertLogs(agent.logger, level="ERROR") as captured,
            patch.object(agent.asyncio, "sleep", new_callable=AsyncMock) as sleep,
            patch.object(agent.random, "uniform", return_value=0),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Gemini API request failed \\(ServerError\\)",
            ):
                await self._run_gemini(error=error)

        self.assertEqual(sleep.await_count, 2)
        log_entry = "\n".join(captured.output)
        self.assertIn("error_type=ServerError", log_entry)
        self.assertIn("status_code=503", log_entry)
        self.assertIn("Temporary outage", log_entry)
        self.assertNotIn(TEST_API_KEY, log_entry)

    async def test_ollama_provider_selection_remains_available(self):
        hub = FakeMCPHub()
        response = SimpleNamespace(
            message=SimpleNamespace(
                content="Ollama is available.",
                thinking="",
                tool_calls=[],
            ),
            done_reason="stop",
        )
        client = SimpleNamespace(chat=AsyncMock(return_value=response))
        with (
            patch.dict(os.environ, {"AI_PROVIDER": "ollama"}),
            patch.object(agent.ollama, "AsyncClient", return_value=client),
            patch.object(agent, "KiranaMCPHub", return_value=hub),
        ):
            result = await agent.run_order_agent("Hi")

        self.assertEqual(result["ai_model"], "qwen3:4b")
        self.assertEqual(result["reply"], "Ollama is available.")
        client.chat.assert_awaited_once()

    async def test_health_reports_active_provider_and_model(self):
        with patch.dict(
            os.environ,
            {
                "AI_PROVIDER": "gemini",
                "GEMINI_MODEL": "gemini-health-test",
            },
        ):
            response = health()

        self.assertEqual(response["ai_provider"], "gemini")
        self.assertEqual(response["ai_model"], "gemini-health-test")


if __name__ == "__main__":
    import unittest

    unittest.main()
