from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from pathlib import Path
import sys
import requests

# Ensure root is in python path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.database import Database
from common.config import CART_PORT, SERVICE_URLS

app = FastAPI(
    title="Zepto Cart Microservice",
    description="Domain: User Cart Session, Quantity Adjustments, and Cart Totals",
    version="1.0.0"
)

DB_PATH = Path(__file__).resolve().parent / "data" / "cart.db"
db = Database(DB_PATH)

def init_db():
    db.execute_script("""
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            image_url TEXT,
            UNIQUE(user_id, product_id)
        );
    """)

init_db()

class CartItemPayload(BaseModel):
    product_id: int
    quantity: int = Field(ge=0)

@app.get("/health")
def health():
    return {"service": "cart-service", "status": "UP", "database": "cart.db (isolated)"}

@app.get("/api/v1/cart/{user_id}")
def get_cart(user_id: str):
    rows = db.fetch_all(
        "SELECT product_id, name, price, quantity, image_url FROM cart_items WHERE user_id = ?",
        (user_id,)
    )
    items = []
    subtotal = 0.0
    total_items = 0
    for r in rows:
        item_total = r[2] * r[3]
        subtotal += item_total
        total_items += r[3]
        items.append({
            "product_id": r[0],
            "name": r[1],
            "price": r[2],
            "quantity": r[3],
            "image_url": r[4],
            "total_price": round(item_total, 2)
        })
    
    # Zepto Free Delivery threshold is Rs 199
    FREE_DELIVERY_THRESHOLD = 199.0
    delivery_fee = 0.0 if subtotal >= FREE_DELIVERY_THRESHOLD or subtotal == 0 else 25.0
    
    return {
        "user_id": user_id,
        "items": items,
        "total_items": total_items,
        "subtotal": round(subtotal, 2),
        "delivery_fee": delivery_fee,
        "total_amount": round(subtotal + delivery_fee, 2),
        "free_delivery_eligible": subtotal >= FREE_DELIVERY_THRESHOLD
    }

@app.post("/api/v1/cart/{user_id}/items")
def update_cart_item(user_id: str, payload: CartItemPayload):
    # If quantity is 0, remove item
    if payload.quantity <= 0:
        db.execute("DELETE FROM cart_items WHERE user_id = ? AND product_id = ?", (user_id, payload.product_id))
        return {"message": "Item removed from cart"}

    # Fetch product details synchronously from Catalogue Service (Domain boundary)
    catalogue_url = f"{SERVICE_URLS['catalogue']}/api/v1/catalog/products/{payload.product_id}"
    try:
        resp = requests.get(catalogue_url, timeout=3.0)
        if resp.status_code != 200:
            raise HTTPException(status_code=404, detail="Product not found in Catalogue service.")
        prod_data = resp.json()
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="Catalogue service unavailable.")

    # Check stock
    if prod_data["stock"] < payload.quantity:
        raise HTTPException(status_code=400, detail=f"Only {prod_data['stock']} items available in stock.")

    # Upsert into cart_items
    db.execute("""
        INSERT INTO cart_items (user_id, product_id, name, price, quantity, image_url)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, product_id) DO UPDATE SET
            quantity = excluded.quantity,
            price = excluded.price
    """, (user_id, payload.product_id, prod_data["name"], prod_data["price"], payload.quantity, prod_data.get("image_url", "🛒")))

    return {"message": "Cart updated", "product_id": payload.product_id, "quantity": payload.quantity}

@app.delete("/api/v1/cart/{user_id}/items/{product_id}")
def remove_cart_item(user_id: str, product_id: int):
    db.execute("DELETE FROM cart_items WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    return {"message": "Item deleted from cart"}

@app.delete("/api/v1/cart/{user_id}/clear")
def clear_cart(user_id: str):
    db.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
    return {"message": "Cart cleared"}
