
import json
import logging
import re
from typing import Any

import ollama

from services.mcp_hub import KiranaMCPHub

logger = logging.getLogger(__name__)

MODEL_NAME = "qwen3:4b"

# Keep the LLM toolset focused and non-overlapping so Qwen3:4b picks tools decisively.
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


async def run_order_agent(
    message: str,
    customer_id: str = "C001",
    history: list[dict[str, str]] | None = None,
    max_turns: int = 8,
) -> dict[str, Any]:
    """Run Qwen3:4b with genuine MCP tool calls over Inventory, Customer, and Billing servers."""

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
            MODEL_NAME,
            bool(customer_id),
            max_turns,
            len(available_tools),
        )

        for turn_number in range(1, max_turns + 1):
            try:
                response = await client.chat(
                    model=MODEL_NAME,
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
                    MODEL_NAME,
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
                MODEL_NAME,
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
                MODEL_NAME,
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
        "ai_model": MODEL_NAME,
        "reply": final_reply,
        "needs_approval": pending_order is not None,
        "order_id": pending_order["id"] if pending_order else None,
        "pending_order": pending_order,
        "mcp_tools_used": tool_trace,
        "mcp_tool_count": len(tool_trace),
    }
