import os
import sqlite3
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from services.agent import get_active_ai_config, run_order_agent
from services.mcp_hub import KiranaMCPHub, call_single_mcp_tool
from database.db import get_connection, init_db

DEFAULT_CORS_ORIGINS = (
    "https://frontend-1tx9.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _cors_origins() -> list[str]:
    configured = os.getenv("CORS_ORIGINS")
    values = configured.split(",") if configured else DEFAULT_CORS_ORIGINS
    origins = [origin.strip().rstrip("/") for origin in values if origin.strip()]
    if not origins:
        origins = list(DEFAULT_CORS_ORIGINS)
    if "*" in origins:
        raise ValueError("CORS_ORIGINS must not contain '*' when credentials are enabled.")
    return origins


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Kirana Store Agent API",
    description="MCP-powered intelligent kirana store assistant",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class OrderItemRequest(BaseModel):
    product_id: int | None = None
    product_name: str | None = None
    quantity: int = Field(default=1, ge=1)


class OrderRequest(BaseModel):
    customer_id: str = "C001"
    message: str | None = None
    history: list[dict[str, str]] | None = None
    items: list[OrderItemRequest] | None = None


class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    price: float = Field(gt=0, allow_inf_nan=False, strict=True)
    stock: int = Field(ge=0, strict=True)


class ConfirmOrderRequest(BaseModel):
    customer_approved: bool = False


class RedeemPointsRequest(BaseModel):
    points_to_redeem: int = 100


@app.get("/api/health")
def health():
    provider, model = get_active_ai_config()
    return {
        "status": "ok",
        "service": "Kirana Store Agent",
        "ai_provider": provider,
        "ai_model": model,
    }


@app.get("/api/inventory")
async def inventory(query: str = Query(default="", description="Optional product name or category filter")):
    result = await call_single_mcp_tool("inventory", "search_products", {"query": query})
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return result


@app.post("/api/inventory", status_code=201)
def add_inventory_product(product: ProductCreateRequest):
    name = product.name.strip()
    category = product.category.strip()
    if not name or not category:
        raise HTTPException(status_code=422, detail="Product name and category are required.")

    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)",
            (name, category, product.price, product.stock),
        )
        created = conn.execute(
            "SELECT id, name, category, price, stock FROM products WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        conn.commit()
        return {"created": True, "product": dict(created)}
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "UNIQUE constraint failed: products.name" in str(exc):
            raise HTTPException(
                status_code=409,
                detail="A product with this name already exists.",
            ) from exc
        raise HTTPException(status_code=400, detail="Product could not be saved.") from exc
    finally:
        conn.close()


@app.get("/api/customers/{customer_id}")
async def customer(customer_id: str):
    async with KiranaMCPHub(domains=("customer", "billing")) as hub:
        details = await hub.call_tool("get_customer_details", {"customer_id": customer_id})
        if not details.get("found"):
            raise HTTPException(status_code=404, detail=details.get("message", f"Customer '{customer_id}' not found."))
        history = await hub.call_tool("get_purchase_history", {"customer_id": customer_id})
        rewards = await hub.call_tool("get_reward_balance", {"customer_id": customer_id})
        shopkeeper = await hub.call_tool("get_shopkeeper_rewards", {})

    return {
        "customer_id": details["customer"]["id"],
        "customer": details["customer"],
        "reward_points": rewards.get("points", details.get("reward_points", 0)),
        "redeemable_discount": rewards.get("redeemable_discount", 0),
        "can_redeem": rewards.get("can_redeem", False),
        "completed_orders": details.get("completed_orders", 0),
        "total_spent": details.get("total_spent", 0),
        "reward_balance": rewards,
        "purchase_history": history.get("orders", []),
        "shopkeeper_rewards": shopkeeper,
    }


@app.get("/api/order/{order_id}")
async def get_order(order_id: str):
    result = await call_single_mcp_tool("billing", "get_order_status", {"order_id": order_id})
    if not result.get("found"):
        raise HTTPException(status_code=404, detail=result.get("error", f"Order '{order_id}' not found."))
    return result


@app.get("/api/shopkeeper/rewards")
async def shopkeeper_rewards():
    return await call_single_mcp_tool("billing", "get_shopkeeper_rewards", {})


@app.get("/api/shopkeeper/orders")
def shopkeeper_orders():
    """Return persisted orders for the demo shopkeeper view; no role authorization is applied."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT o.id, o.customer_id, c.name AS customer_name, c.phone AS customer_phone,
                   o.total, o.status, o.created_at,
                   oi.id AS item_id, oi.product_id, p.name AS product_name,
                   oi.quantity, oi.unit_price
            FROM orders o
            LEFT JOIN customers c ON c.id = o.customer_id
            LEFT JOIN order_items oi ON oi.order_id = o.id
            LEFT JOIN products p ON p.id = oi.product_id
            ORDER BY o.created_at DESC, o.rowid DESC, oi.id ASC
            """
        ).fetchall()
    finally:
        conn.close()

    orders_by_id = {}
    for row in rows:
        order = orders_by_id.get(row["id"])
        if order is None:
            order = {
                "id": row["id"],
                "customer_id": row["customer_id"],
                "customer_name": row["customer_name"],
                "customer_phone": row["customer_phone"],
                "total": float(row["total"]),
                "status": row["status"],
                "created_at": row["created_at"],
                "items": [],
            }
            orders_by_id[row["id"]] = order
        if row["item_id"] is not None:
            quantity = int(row["quantity"])
            unit_price = float(row["unit_price"])
            order["items"].append(
                {
                    "product_id": row["product_id"],
                    "product_name": row["product_name"],
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "line_total": round(quantity * unit_price, 2),
                }
            )

    orders = list(orders_by_id.values())
    return {"count": len(orders), "orders": orders}


def _raise_shopkeeper_action_error(result: dict[str, Any], action: str) -> None:
    error = result.get("error", f"Could not {action} this order.")
    if "not found" in error.lower():
        raise HTTPException(status_code=404, detail=result)
    if (
        result.get("invalid_transition")
        or result.get("duplicate")
        or "insufficient stock" in error.lower()
    ):
        raise HTTPException(status_code=409, detail=result)
    raise HTTPException(status_code=400, detail=result)


@app.post("/api/shopkeeper/orders/{order_id}/accept")
async def shopkeeper_accept_order(order_id: str):
    """Demo-only write operation; no backend role authorization is applied."""
    result = await call_single_mcp_tool("billing", "accept_order", {"order_id": order_id})
    if not result.get("accepted"):
        _raise_shopkeeper_action_error(result, "accept")
    return result


@app.post("/api/shopkeeper/orders/{order_id}/reject")
async def shopkeeper_reject_order(order_id: str):
    """Demo-only write operation; no backend role authorization is applied."""
    result = await call_single_mcp_tool("billing", "reject_order", {"order_id": order_id})
    if not result.get("rejected"):
        _raise_shopkeeper_action_error(result, "reject")
    return result


@app.post("/api/order")
async def process_order(order: OrderRequest):
    customer_id = order.customer_id.strip() or "C001"

    if order.message and order.message.strip():
        try:
            return await run_order_agent(
                message=order.message.strip(),
                customer_id=customer_id,
                history=order.history,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"AI agent execution failed: {exc}")

    if order.items:
        item_dicts = [item.model_dump(exclude_none=True) for item in order.items]
        result = await call_single_mcp_tool(
            "billing",
            "create_pending_order",
            {"customer_id": customer_id, "items": item_dicts},
        )
        if not result.get("created"):
            raise HTTPException(status_code=400, detail=result)
        pending_order = result["order"]
        return {
            "status": "awaiting_approval",
            "customer_id": customer_id,
            "ai_model": None,
            "reply": result.get("message", "Draft bill created. Please confirm to place the order."),
            "needs_approval": True,
            "order_id": pending_order["id"],
            "pending_order": pending_order,
            "estimated_points_to_earn": result.get("estimated_points_to_earn", 0),
            "mcp_tools_used": [
                {
                    "server": "billing",
                    "tool": "create_pending_order",
                    "arguments": {"customer_id": customer_id, "items": item_dicts},
                    "result": result,
                }
            ],
            "mcp_tool_count": 1,
        }

    raise HTTPException(status_code=400, detail="Provide either 'message' or 'items' to process an order.")


@app.post("/api/order/{order_id}/confirm")
async def confirm_order_endpoint(
    order_id: str,
    payload: ConfirmOrderRequest = Body(default=ConfirmOrderRequest()),
):
    if payload.customer_approved is not True:
        raise HTTPException(
            status_code=400,
            detail="Explicit customer approval (customer_approved=true) is required before confirming an order.",
        )

    result = await call_single_mcp_tool(
        "billing",
        "confirm_order",
        {"order_id": order_id, "customer_approved": True},
    )
    if not result.get("approved"):
        err = result.get("error", "Customer approval failed.")
        if "not found" in err.lower():
            raise HTTPException(status_code=404, detail=result)
        if result.get("invalid_transition"):
            raise HTTPException(status_code=409, detail=result)
        raise HTTPException(status_code=400, detail=result)

    order = result["order"]
    result["status"] = str(order["status"]).lower()
    result["confirmed"] = order["status"] == "CONFIRMED"
    return result


@app.post("/api/order/{order_id}/redeem")
async def redeem_order_points(
    order_id: str,
    payload: RedeemPointsRequest = Body(default=RedeemPointsRequest()),
):
    result = await call_single_mcp_tool(
        "billing",
        "redeem_points",
        {"order_id": order_id, "points_to_redeem": payload.points_to_redeem},
    )
    if not result.get("redeemed"):
        err = result.get("error", "Point redemption failed.")
        if "not found" in err.lower():
            raise HTTPException(status_code=404, detail=result)
        raise HTTPException(status_code=400, detail=result)
    return result
