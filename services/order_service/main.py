from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional
from pathlib import Path
import sys
import uuid
import time
import json
import requests

# Ensure root is in python path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.database import Database
from common.config import ORDER_PORT, SERVICE_URLS
from common.event_bus import event_bus

app = FastAPI(
    title="Zepto Orders Microservice",
    description="Domain: Order Lifecycle, Status Transitions, and Async Event Emission",
    version="1.0.0"
)

DB_PATH = Path(__file__).resolve().parent / "data" / "orders.db"
db = Database(DB_PATH)

def init_db():
    db.execute_script("""
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            items_json TEXT NOT NULL,
            total_amount REAL NOT NULL,
            delivery_address TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PLACED',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
    """)

init_db()

class OrderCreatePayload(BaseModel):
    user_id: str
    delivery_address: str = "Flat 402, Green Meadows, Hyderabad"
    payment_method: str = "UPI"

class OrderStatusUpdate(BaseModel):
    status: str

@app.get("/health")
def health():
    return {"service": "order-service", "status": "UP", "database": "orders.db (isolated)"}

@app.get("/api/v1/orders")
def list_all_orders():
    """Endpoint to view all orders directly from orders.db."""
    rows = db.fetch_all(
        "SELECT id, user_id, items_json, total_amount, delivery_address, status, created_at, updated_at FROM orders ORDER BY created_at DESC"
    )
    return [
        {
            "order_id": r[0],
            "user_id": r[1],
            "items": json.loads(r[2]),
            "total_amount": r[3],
            "delivery_address": r[4],
            "status": r[5],
            "created_at": r[6],
            "updated_at": r[7]
        }
        for r in rows
    ]

@app.post("/api/v1/orders", status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreatePayload):
    # 1. Fetch current cart from Cart Service (Sync REST integration)
    cart_url = f"{SERVICE_URLS['cart']}/api/v1/cart/{payload.user_id}"
    try:
        cart_resp = requests.get(cart_url, timeout=3.0)
        if cart_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Unable to retrieve user cart.")
        cart_data = cart_resp.json()
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="Cart service is currently unavailable.")

    if not cart_data["items"]:
        raise HTTPException(status_code=400, detail="Cannot place order with an empty cart.")

    # 2. Reserve / Deduct Stock in Catalogue Service (Sync REST with Compensation logic)
    for item in cart_data["items"]:
        stock_url = f"{SERVICE_URLS['catalogue']}/api/v1/catalog/products/{item['product_id']}/stock"
        try:
            stock_resp = requests.patch(stock_url, json={"stock_delta": -item["quantity"]}, timeout=3.0)
            if stock_resp.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Insufficient stock for {item['name']}.")
        except requests.RequestException:
            raise HTTPException(status_code=503, detail="Catalogue service communication failed during stock deduction.")

    # 3. Create Order Record in isolated orders.db
    order_id = f"ZP-{str(uuid.uuid4())[:8].upper()}"
    now = time.time()
    db.execute("""
        INSERT INTO orders (id, user_id, items_json, total_amount, delivery_address, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 'PLACED', ?, ?)
    """, (order_id, payload.user_id, json.dumps(cart_data["items"]), cart_data["total_amount"], payload.delivery_address, now, now))

    # 4. Clear Cart (Sync call to Cart Service)
    try:
        requests.delete(f"{SERVICE_URLS['cart']}/api/v1/cart/{payload.user_id}/clear", timeout=2.0)
    except Exception:
        pass # Non-blocking

    # 5. Emit Async Domain Event for Eventual Consistency (Async Messaging)
    event_bus.publish("order.created", {
        "order_id": order_id,
        "user_id": payload.user_id,
        "amount": cart_data["total_amount"],
        "payment_method": payload.payment_method,
        "delivery_address": payload.delivery_address,
        "item_count": cart_data["total_items"]
    })

    return {
        "order_id": order_id,
        "status": "PLACED",
        "total_amount": cart_data["total_amount"],
        "estimated_delivery": "10 minutes",
        "delivery_address": payload.delivery_address,
        "message": "Order created successfully. Async processing dispatched."
    }

@app.get("/api/v1/orders/{order_id}")
def get_order(order_id: str):
    row = db.fetch_one(
        "SELECT id, user_id, items_json, total_amount, delivery_address, status, created_at FROM orders WHERE id = ?",
        (order_id,)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Order not found.")
    return {
        "order_id": row[0],
        "user_id": row[1],
        "items": json.loads(row[2]),
        "total_amount": row[3],
        "delivery_address": row[4],
        "status": row[5],
        "created_at": row[6]
    }

@app.get("/api/v1/orders/user/{user_id}")
def list_user_orders(user_id: str):
    rows = db.fetch_all(
        "SELECT id, total_amount, status, created_at, delivery_address, items_json FROM orders WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,)
    )
    return [
        {
            "order_id": r[0],
            "total_amount": r[1],
            "status": r[2],
            "created_at": r[3],
            "delivery_address": r[4],
            "items": json.loads(r[5])
        }
        for r in rows
    ]

@app.patch("/api/v1/orders/{order_id}/status")
def update_order_status(order_id: str, payload: OrderStatusUpdate):
    row = db.fetch_one("SELECT status FROM orders WHERE id = ?", (order_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Order not found.")
    
    db.execute(
        "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
        (payload.status, time.time(), order_id)
    )
    
    # Publish event
    event_bus.publish("order.status_updated", {
        "order_id": order_id,
        "new_status": payload.status
    })
    
    return {"order_id": order_id, "previous_status": row[0], "current_status": payload.status}
