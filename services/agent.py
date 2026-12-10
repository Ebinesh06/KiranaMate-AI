
import asyncio
import json
import logging
import os
import random
import re
from typing import Any

import ollama
from dotenv import load_dotenv
from google import genai
from google.genai.errors import APIError
from google.genai import types

from services.mcp_hub import KiranaMCPHub

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
OLLAMA_MODEL_NAME = "qwen3:4b"
GEMINI_REQUEST_MAX_ATTEMPTS = 3
GEMINI_RETRY_BASE_DELAY_SECONDS = 0.25
GEMINI_RETRY_MAX_DELAY_SECONDS = 1.0
GEMINI_RETRY_JITTER_SECONDS = 0.1


def _safe_gemini_error_message(exc: Exception) -> str:
    if not isinstance(exc, APIError) or not isinstance(exc.message, str):
        return "No safe provider message available."

    message = exc.message
    for name, value in os.environ.items():
        if value and any(
            marker in name.upper()
            for marker in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH")
        ):
            message = message.replace(value, "[REDACTED]")

    message = re.sub(
        r"(?i)(authorization|x-api-key|api-key)\s*[:=]\s*[^,\s]+",
        r"\1=[REDACTED]",
        message,
    )
    message = re.sub(r"[\r\n\t]+", " ", message)
    return message[:500] or "No safe provider message available."


async def _generate_gemini_content(
    async_client: Any,
    model: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
    turn_number: int,
) -> Any:
    attempt = 1
    while True:
        try:
            return await async_client.models.generate_content(
                model=model,
                contents=list(contents),
                config=config,
            )
        except Exception as exc:
            if (
                not isinstance(exc, APIError)
                or exc.code != 503
                or attempt >= GEMINI_REQUEST_MAX_ATTEMPTS
            ):
                raise

            exponential_delay = min(
                GEMINI_RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1)),
                GEMINI_RETRY_MAX_DELAY_SECONDS,
            )
            delay = min(
                exponential_delay + random.uniform(0, GEMINI_RETRY_JITTER_SECONDS),
                GEMINI_RETRY_MAX_DELAY_SECONDS,
            )
            logger.warning(
                "Retrying Gemini request model=%s turn=%d attempt=%d/%d "
                "status_code=503 delay_seconds=%.2f",
                model,
                turn_number,
                attempt + 1,
                GEMINI_REQUEST_MAX_ATTEMPTS,
                delay,
            )
            await asyncio.sleep(delay)
            attempt += 1


def get_active_ai_config() -> tuple[str, str]:
    provider = os.getenv("AI_PROVIDER", "gemini").strip().lower() or "gemini"
    if provider not in {"gemini", "ollama"}:
        raise ValueError("AI_PROVIDER must be either 'gemini' or 'ollama'.")
    if provider == "gemini":
        model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
    else:
        model = OLLAMA_MODEL_NAME
    return provider, model

# Keep the LLM toolset focused and non-overlapping across providers.
# confirm_order and redeem_points are executed via explicit customer endpoints,
# preventing an LLM from confirming or deducting stock without customer approval.
AGENT_EXCLUDED_TOOLS = {
    "confirm_order",
    "redeem_points",
    "get_order_status",
    "get_shopkeeper_rewards",
    "get_customer_details",
    "calculate_order_total",
    "check_stock",
    "get_purchase_history",
}

SYSTEM_PROMPT = """You are KiranaMate AI, a fast and friendly assistant for an Indian kirana store.
Common Hindi/Hinglish items:
- cheeni/shakkar -> Sugar 1kg | chawal -> Rice 1kg | doodh -> Milk 1L
- maggi -> Maggi 2-Minute Noodles | parle g -> Parle-G Biscuits | good day -> Good Day Biscuits

Rules (be decisive, keep thinking under 2 sentences):
1. Always call MCP tools for real data; never guess stock, prices, or points.
2. For "pichli baar wala <item>", call `get_previous_products(customer_id, query=...)` AND `check_availability` for any other items in the same turn.
3. If an item is out of stock (stock=0), call `search_products(query=<category>)` if needed to find alternatives, then ask the customer to choose an available alternative.
4. If ambiguous (e.g., "biscuit" without "pichli baar wala"), call `search_products(query="biscuit")` and ask the customer to pick one.
5. Once all items are clear and in stock, call `create_pending_order(customer_id, items)` and present the draft bill for explicit approval. Never confirm an order yourself."""


def _convert_gemini_schema(schema: dict[str, Any]) -> types.Schema:
    type_name = str(schema.get("type", "object")).upper()
    schema_type = getattr(types.Type, type_name, None)
    if schema_type is None:
        raise ValueError(f"Unsupported MCP JSON schema type: {type_name.lower()}")

    converted: dict[str, Any] = {"type": schema_type}
    description = schema.get("description")
    if isinstance(description, str) and description:
        converted["description"] = description
    if isinstance(schema.get("enum"), list):
        converted["enum"] = [str(value) for value in schema["enum"]]
    required = schema.get("required")
    if isinstance(required, list):
        converted["required"] = required

    properties = schema.get("properties")
    if isinstance(properties, dict):
        converted["properties"] = {
            name: _convert_gemini_schema(property_schema)
            for name, property_schema in properties.items()
            if isinstance(property_schema, dict)
        }

    items = schema.get("items")
    if isinstance(items, dict):
        if (
            items.get("type") == "object"
            and items.get("additionalProperties") is True
            and not items.get("properties")
        ):
            converted["items"] = types.Schema(
                type=types.Type.OBJECT,
                description="Product item identified by ID or name, with an optional quantity.",
                properties={
                    "product_id": types.Schema(type=types.Type.INTEGER),
                    "product_name": types.Schema(type=types.Type.STRING),
                    "quantity": types.Schema(type=types.Type.INTEGER),
                },
            )
        else:
            converted["items"] = _convert_gemini_schema(items)

    return types.Schema(**converted)


def _gemini_tools(mcp_tools: list[dict[str, Any]]) -> list[types.Tool]:
    declarations = []
    for tool in mcp_tools:
        function = tool["function"]
        schema = function.get("parameters") or {"type": "object"}
        declarations.append(
            types.FunctionDeclaration(
                name=function["name"],
                description=function.get("description") or "",
                parameters=_convert_gemini_schema(schema),
            )
        )
    return [types.Tool(function_declarations=declarations)] if declarations else []


def _strip_thinking(text: str) -> str:
    if "</think>" in text:
        text = text.split("</think>", 1)[-1]
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    if "<think>" in text:
        text = text.split("<think>", 1)[0]
    return text.strip()


def _fallback_reply(
    pending_order: dict[str, Any] | None,
    clarification_needed: bool,
) -> str:
    if pending_order:
        order_id = pending_order.get("id", "your order")
        return (
            f"Your draft order {order_id} is ready and still needs your approval. "
            "Please review it before confirming."
        )
    if clarification_needed:
        return (
            "I couldn't complete the availability check. Please clarify the "
            "product or quantity and try again."
        )
    return "Maaf kijiye, I couldn't complete that request just now. Please try again."


def _summarize_tool_result(result: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {"fields": sorted(result)}
    for key in ("created", "found", "available", "all_available", "ambiguous", "count"):
        if key in result and isinstance(result[key], (bool, int, float, str)):
            summary[key] = result[key]
    if "error" in result:
        summary["has_error"] = True
    for key in ("products", "results"):
        if isinstance(result.get(key), list):
            summary[f"{key}_count"] = len(result[key])
    order = result.get("order")
    if isinstance(order, dict):
        summary["order_status"] = order.get("status")
    return summary


def _normalize_tool_args(
    tool_name: str,
    raw_args: Any,
    customer_id: str,
) -> dict[str, Any]:
    if isinstance(raw_args, str):
        try:
            args = json.loads(raw_args)
        except json.JSONDecodeError:
            args = {}
    elif isinstance(raw_args, dict):
        args = dict(raw_args)
    else:
        args = {}

    if tool_name in {
        "get_customer_details",
        "get_purchase_history",
        "get_previous_products",
        "get_reward_balance",
        "create_pending_order",
        "calculate_order_total",
    }:
        if not args.get("customer_id"):
            args["customer_id"] = customer_id

    return args


async def _run_ollama_agent(
    message: str,
    customer_id: str = "C001",
    history: list[dict[str, str]] | None = None,
    max_turns: int = 8,
) -> dict[str, Any]:
    """Run Qwen3:4b with genuine MCP tool calls over all three MCP servers."""

    client = ollama.AsyncClient()
    tool_trace: list[dict[str, Any]] = []
    pending_order: dict[str, Any] | None = None
    clarification_needed = False

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "system",
            "content": (
                f"Active customer_id: {customer_id}. "
                f"Always pass customer_id='{customer_id}' "
                "when calling customer or billing tools."
            ),
        },
    ]

    if history:
        for turn in history[-8:]:
            role = turn.get("role")
            content = turn.get("content", "")

            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": message})

    async with KiranaMCPHub() as hub:
        available_tools = hub.get_ollama_tools(
            exclude=AGENT_EXCLUDED_TOOLS
        )

        final_reply = ""
        agent_error = False
        termination_reason = "unknown"
        logger.info(
            "Starting order agent model=%s customer_id_present=%s max_turns=%d tool_count=%d",
            OLLAMA_MODEL_NAME,
            bool(customer_id),
            max_turns,
            len(available_tools),
        )

        for turn_number in range(1, max_turns + 1):
            try:
                response = await client.chat(
                    model=OLLAMA_MODEL_NAME,
                    messages=messages,
                    tools=available_tools,
                    think=False,
                    keep_alive="10m",
                    options={
                        "temperature": 0.1,
                        "num_ctx": 4096,
                        "num_predict": 1024,
                    },
                )
            except Exception:
                logger.exception(
                    "Ollama chat request failed model=%s turn=%d",
                    OLLAMA_MODEL_NAME,
                    turn_number,
                )
                raise

            assistant_msg = response.message
            tool_calls = getattr(assistant_msg, "tool_calls", None) or []
            assistant_content = _strip_thinking(
                assistant_msg.content or ""
            )
            done_reason = getattr(response, "done_reason", None)
            logger.info(
                "Ollama response model=%s turn=%d done_reason=%s content_chars=%d "
                "has_thinking=%s tool_calls=%s",
                OLLAMA_MODEL_NAME,
                turn_number,
                done_reason,
                len(assistant_content),
                bool(getattr(assistant_msg, "thinking", None)),
                [
                    getattr(getattr(call, "function", None), "name", "unknown")
                    for call in tool_calls
                ],
            )

            msg_dict: dict[str, Any] = {
                "role": "assistant",
                "content": assistant_content,
            }

            if tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                    }
                    for tc in tool_calls
                ]

            messages.append(msg_dict)

            if not tool_calls:
                if done_reason == "length":
                    termination_reason = "output_limit"
                    agent_error = True
                    final_reply = _fallback_reply(
                        pending_order,
                        clarification_needed,
                    )
                    logger.warning(
                        "Order agent stopped on output limit with no tool calls "
                        "(turn=%d content_chars=%d)",
                        turn_number,
                        len(assistant_content),
                    )
                elif not assistant_content:
                    termination_reason = "empty_model_response"
                    agent_error = True
                    final_reply = _fallback_reply(
                        pending_order,
                        clarification_needed,
                    )
                    logger.warning(
                        "Order agent received an empty assistant response "
                        "(turn=%d done_reason=%s)",
                        turn_number,
                        done_reason,
                    )
                else:
                    termination_reason = "assistant_response"
                    final_reply = assistant_content
                break

            for tc in tool_calls:
                t_name = tc.function.name

                t_args = _normalize_tool_args(
                    t_name,
                    tc.function.arguments,
                    customer_id,
                )

                if t_name in AGENT_EXCLUDED_TOOLS:
                    t_result = {
                        "error": (
                            f"Tool '{t_name}' requires explicit "
                            "customer approval via the confirmation action."
                        )
                    }
                else:
                    logger.info(
                        "Executing MCP tool server=%s tool=%s argument_keys=%s",
                        hub.tool_to_domain.get(t_name, "unknown"),
                        t_name,
                        sorted(t_args),
                    )
                    try:
                        t_result = await hub.call_tool(t_name, t_args)
                    except Exception as exc:
                        logger.exception(
                            "MCP tool execution raised server=%s tool=%s",
                            hub.tool_to_domain.get(t_name, "unknown"),
                            t_name,
                        )
                        t_result = {
                            "error": (
                                "MCP tool execution failed "
                                f"({type(exc).__name__})."
                            )
                        }

                logger.info(
                    "MCP tool result server=%s tool=%s summary=%s",
                    hub.tool_to_domain.get(t_name, "unknown"),
                    t_name,
                    _summarize_tool_result(t_result),
                )

                tool_trace.append(
                    {
                        "server": hub.tool_to_domain.get(
                            t_name, "unknown"
                        ),
                        "tool": t_name,
                        "arguments": t_args,
                        "result": t_result,
                    }
                )

                if (
                    t_name == "create_pending_order"
                    and t_result.get("created") is True
                ):
                    pending_order = t_result.get("order")

                if t_name == "check_stock" and (
                    t_result.get("ambiguous")
                    or t_result.get("available") is False
                ):
                    clarification_needed = True

                if (
                    t_name == "check_availability"
                    and t_result.get("all_available") is False
                ):
                    clarification_needed = True

                messages.append(
                    {
                        "role": "tool",
                        "tool_name": t_name,
                        "content": json.dumps(
                            t_result,
                            ensure_ascii=False,
                        ),
                    }
                )

        else:
            termination_reason = "max_turns_exceeded"
            agent_error = True
            final_reply = _fallback_reply(
                pending_order,
                clarification_needed,
            )
            logger.warning(
                "Order agent reached max turns model=%s max_turns=%d",
                OLLAMA_MODEL_NAME,
                max_turns,
            )

        if not final_reply.strip():
            termination_reason = "empty_final_reply"
            agent_error = True
            final_reply = _fallback_reply(
                pending_order,
                clarification_needed,
            )
            logger.error("Order agent final reply was empty; applying fallback")

    status = (
        "awaiting_approval"
        if pending_order
        else (
            "clarification_needed"
            if clarification_needed
            else "error"
            if agent_error
            else "responded"
        )
    )

    logger.info(
        "Order agent terminated reason=%s status=%s tool_count=%d reply_chars=%d",
        termination_reason,
        status,
        len(tool_trace),
        len(final_reply),
    )

    return {
        "status": status,
        "customer_id": customer_id,
        "ai_model": OLLAMA_MODEL_NAME,
        "reply": final_reply,
        "needs_approval": pending_order is not None,
        "order_id": pending_order["id"] if pending_order else None,
        "pending_order": pending_order,
        "mcp_tools_used": tool_trace,
        "mcp_tool_count": len(tool_trace),
    }


async def _run_gemini_agent(
    message: str,
    customer_id: str,
    history: list[dict[str, str]] | None,
    max_turns: int,
    model: str,
) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")

    client = genai.Client(api_key=api_key)
    async_client = client.aio
    tool_trace: list[dict[str, Any]] = []
    pending_order: dict[str, Any] | None = None
    clarification_needed = False
    agent_error = False
    termination_reason = "unknown"
    final_reply = ""

    system_instruction = (
        f"{SYSTEM_PROMPT}\n"
        f"Active customer_id: {customer_id}. "
        f"Always pass customer_id='{customer_id}' when calling customer or billing tools."
    )
    contents: list[types.Content] = []
    if history:
        for turn in history[-8:]:
            role = turn.get("role")
            content = turn.get("content", "")
            if role in {"user", "assistant"} and content:
                contents.append(
                    types.Content(
                        role="model" if role == "assistant" else "user",
                        parts=[types.Part.from_text(text=content)],
                    )
                )
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=message)])
    )

    try:
        async with KiranaMCPHub() as hub:
            available_tools = hub.get_ollama_tools(
                exclude=AGENT_EXCLUDED_TOOLS
            )
            gemini_tools = _gemini_tools(available_tools)
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=gemini_tools,
                temperature=0.1,
                max_output_tokens=1024,
            )
            logger.info(
                "Starting order agent provider=gemini model=%s customer_id_present=%s "
                "max_turns=%d tool_count=%d",
                model,
                bool(customer_id),
                max_turns,
                len(available_tools),
            )

            for turn_number in range(1, max_turns + 1):
                try:
                    response = await _generate_gemini_content(
                        async_client,
                        model,
                        contents,
                        config,
                        turn_number,
                    )
                except Exception as exc:
                    status_code = getattr(exc, "code", None)
                    if not isinstance(status_code, int):
                        status_code = getattr(exc, "status_code", None)
                    if not isinstance(status_code, int):
                        response_object = getattr(exc, "response", None)
                        status_code = getattr(response_object, "status_code", None)
                    if not isinstance(status_code, int):
                        status_code = None
                    logger.error(
                        "Gemini request failed model=%s turn=%d error_type=%s "
                        "status_code=%s message=%s",
                        model,
                        turn_number,
                        type(exc).__name__,
                        status_code,
                        _safe_gemini_error_message(exc),
                    )
                    raise RuntimeError(
                        f"Gemini API request failed ({type(exc).__name__})."
                    ) from exc

                candidates = getattr(response, "candidates", None) or []
                candidate = candidates[0] if candidates else None
                candidate_content = getattr(candidate, "content", None)
                parts = getattr(candidate_content, "parts", None) or []
                function_calls = [
                    part.function_call
                    for part in parts
                    if getattr(part, "function_call", None)
                    and getattr(part.function_call, "name", None)
                ]
                text = _strip_thinking(
                    "\n".join(
                        part.text
                        for part in parts
                        if isinstance(getattr(part, "text", None), str)
                        and part.text
                    )
                )
                finish_reason = getattr(candidate, "finish_reason", None)
                finish_name = getattr(
                    finish_reason,
                    "name",
                    str(finish_reason or ""),
                ).upper()
                logger.info(
                    "Gemini response model=%s turn=%d finish_reason=%s "
                    "content_chars=%d function_calls=%s",
                    model,
                    turn_number,
                    finish_name or "unspecified",
                    len(text),
                    [call.name for call in function_calls],
                )

                if candidate_content is not None:
                    contents.append(candidate_content)

                if not function_calls:
                    if "MAX_TOKENS" in finish_name or not text:
                        termination_reason = (
                            "output_limit" if "MAX_TOKENS" in finish_name
                            else "empty_model_response"
                        )
                        agent_error = True
                        final_reply = _fallback_reply(
                            pending_order,
                            clarification_needed,
                        )
                        logger.warning(
                            "Gemini returned no complete text or function call "
                            "(turn=%d finish_reason=%s content_chars=%d)",
                            turn_number,
                            finish_name or "unspecified",
                            len(text),
                        )
                    else:
                        termination_reason = "assistant_response"
                        final_reply = text
                    break

                function_responses: list[types.Part] = []
                for function_call in function_calls:
                    tool_name = function_call.name
                    tool_args = _normalize_tool_args(
                        tool_name,
                        getattr(function_call, "args", None),
                        customer_id,
                    )
                    if tool_name in AGENT_EXCLUDED_TOOLS:
                        tool_result = {
                            "error": (
                                f"Tool '{tool_name}' requires explicit "
                                "customer approval via the confirmation action."
                            )
                        }
                    else:
                        logger.info(
                            "Executing MCP tool server=%s tool=%s argument_keys=%s",
                            hub.tool_to_domain.get(tool_name, "unknown"),
                            tool_name,
                            sorted(tool_args),
                        )
                        try:
                            tool_result = await hub.call_tool(tool_name, tool_args)
                        except Exception as exc:
                            logger.exception(
                                "MCP tool execution raised server=%s tool=%s",
                                hub.tool_to_domain.get(tool_name, "unknown"),
                                tool_name,
                            )
                            tool_result = {
                                "error": (
                                    "MCP tool execution failed "
                                    f"({type(exc).__name__})."
                                )
                            }

                    logger.info(
                        "MCP tool result server=%s tool=%s summary=%s",
                        hub.tool_to_domain.get(tool_name, "unknown"),
                        tool_name,
                        _summarize_tool_result(tool_result),
                    )
                    tool_trace.append(
                        {
                            "server": hub.tool_to_domain.get(tool_name, "unknown"),
                            "tool": tool_name,
                            "arguments": tool_args,
                            "result": tool_result,
                        }
                    )
                    if (
                        tool_name == "create_pending_order"
                        and tool_result.get("created") is True
                    ):
                        pending_order = tool_result.get("order")
                    if (
                        tool_name == "check_availability"
                        and tool_result.get("all_available") is False
                    ):
                        clarification_needed = True
                    if tool_name == "check_stock" and (
                        tool_result.get("ambiguous")
                        or tool_result.get("available") is False
                    ):
                        clarification_needed = True

                    function_responses.append(
                        types.Part.from_function_response(
                            name=tool_name,
                            response=tool_result,
                        )
                    )

                contents.append(
                    types.Content(role="user", parts=function_responses)
                )
            else:
                termination_reason = "max_turns_exceeded"
                agent_error = True
                final_reply = _fallback_reply(
                    pending_order,
                    clarification_needed,
                )
                logger.warning(
                    "Gemini agent reached max turns model=%s max_turns=%d",
                    model,
                    max_turns,
                )

            if not final_reply.strip():
                termination_reason = "empty_final_reply"
                agent_error = True
                final_reply = _fallback_reply(
                    pending_order,
                    clarification_needed,
                )
                logger.error("Gemini final reply was empty; applying fallback")
    finally:
        try:
            await async_client.aclose()
        except Exception as exc:
            logger.warning(
                "Gemini client close failed error_type=%s",
                type(exc).__name__,
            )

    status = (
        "awaiting_approval"
        if pending_order
        else (
            "clarification_needed"
            if clarification_needed
            else "error"
            if agent_error
            else "responded"
        )
    )
    logger.info(
        "Order agent terminated provider=gemini reason=%s status=%s "
        "tool_count=%d reply_chars=%d",
        termination_reason,
        status,
        len(tool_trace),
        len(final_reply),
    )
    return {
        "status": status,
        "customer_id": customer_id,
        "ai_model": model,
        "reply": final_reply,
        "needs_approval": pending_order is not None,
        "order_id": pending_order["id"] if pending_order else None,
        "pending_order": pending_order,
        "mcp_tools_used": tool_trace,
        "mcp_tool_count": len(tool_trace),
    }


async def run_order_agent(
    message: str,
    customer_id: str = "C001",
    history: list[dict[str, str]] | None = None,
    max_turns: int = 8,
) -> dict[str, Any]:
    provider, model = get_active_ai_config()
    if provider == "gemini":
        return await _run_gemini_agent(
            message,
            customer_id,
            history,
            max_turns,
            model,
        )
    return await _run_ollama_agent(
        message,
        customer_id,
        history,
        max_turns,
    )
