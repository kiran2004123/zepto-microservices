from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field
from typing import List, Optional
from pathlib import Path
import sys

# Ensure root is in python path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.database import Database
from common.config import CATALOGUE_PORT

app = FastAPI(
    title="Zepto Catalogue Microservice",
    description="Domain: Product Catalog, Categories, and Real-time Stock per Service",
    version="1.0.0"
)

DB_PATH = Path(__file__).resolve().parent / "data" / "catalogue.db"
db = Database(DB_PATH)

def init_db():
    db.execute_script("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            unit TEXT NOT NULL,
            stock INTEGER NOT NULL DEFAULT 50,
            image_url TEXT,
            discount_pct INTEGER DEFAULT 0
        );
    """)
    # Seed initial Zepto grocery catalogue if empty
    count = db.fetch_one("SELECT COUNT(*) FROM products")[0]
    if count == 0:
        seed_products = [
            ("Amul Taaza Fresh Toned Milk", "Dairy & Bread", 27.0, "500 ml", 120, "🥛", 0),
            ("Modern 100% Whole Wheat Bread", "Dairy & Bread", 45.0, "400 g", 85, "🍞", 10),
            ("Nandini Salted Butter", "Dairy & Bread", 58.0, "100 g", 40, "🧈", 5),
            ("Farm Fresh Large White Eggs", "Dairy & Bread", 56.0, "Pack of 6", 60, "🥚", 0),
            ("Fresh Hybrid Tomatoes", "Fruits & Vegetables", 22.0, "500 g", 150, "🍅", 15),
            ("New Crop Fresh Potatoes (Aaloo)", "Fruits & Vegetables", 35.0, "1 kg", 200, "🥔", 0),
            ("Fresh Green Coriander (Kothmir)", "Fruits & Vegetables", 15.0, "100 g", 75, "🌿", 0),
            ("Robusta Fresh Bananas", "Fruits & Vegetables", 42.0, "500 g", 90, "🍌", 10),
            ("Lay's India's Magic Masala Chips", "Snacks & Munchies", 20.0, "50 g", 180, "🥔", 0),
            ("Kurkure Masala Munch", "Snacks & Munchies", 20.0, "75 g", 140, "🌶️", 0),
            ("Haldiram's Bhujia Sev", "Snacks & Munchies", 55.0, "150 g", 65, "🥨", 5),
            ("Tata Tea Gold Strong Blend", "Beverages", 140.0, "250 g", 50, "☕", 12),
            ("Nescafe Classic Instant Coffee", "Beverages", 95.0, "50 g", 45, "☕", 8),
            ("Coca-Cola Zero Sugar Can", "Beverages", 40.0, "300 ml", 110, "🥤", 0)
        ]
        for p in seed_products:
            db.execute(
                "INSERT INTO products (name, category, price, unit, stock, image_url, discount_pct) VALUES (?, ?, ?, ?, ?, ?, ?)",
                p
            )

init_db()

class ProductCreate(BaseModel):
    name: str
    category: str
    price: float = Field(gt=0)
    unit: str
    stock: int = Field(ge=0)
    image_url: str = "🛒"
    discount_pct: int = Field(default=0, ge=0, le=100)

class StockUpdate(BaseModel):
    stock_delta: int

@app.get("/health")
def health():
    return {"service": "catalogue-service", "status": "UP", "database": "catalogue.db (isolated)"}

@app.get("/api/v1/catalog/products")
def list_products(category: Optional[str] = None, search: Optional[str] = None):
    query = "SELECT id, name, category, price, unit, stock, image_url, discount_pct FROM products WHERE 1=1"
    params = []
    if category:
        query += " AND category = ?"
        params.append(category)
    if search:
        query += " AND (name LIKE ? OR category LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term])
    
    rows = db.fetch_all(query, tuple(params))
    return [
        {
            "id": r[0], "name": r[1], "category": r[2], "price": r[3],
            "unit": r[4], "stock": r[5], "image_url": r[6], "discount_pct": r[7]
        }
        for r in rows
    ]

@app.get("/api/v1/catalog/products/{product_id}")
def get_product(product_id: int):
    row = db.fetch_one(
        "SELECT id, name, category, price, unit, stock, image_url, discount_pct FROM products WHERE id = ?",
        (product_id,)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Product not found in catalogue.")
    return {
        "id": row[0], "name": row[1], "category": row[2], "price": row[3],
        "unit": row[4], "stock": row[5], "image_url": row[6], "discount_pct": row[7]
    }

@app.post("/api/v1/catalog/products", status_code=status.HTTP_201_CREATED)
def create_product(product: ProductCreate):
    new_id = db.execute(
        "INSERT INTO products (name, category, price, unit, stock, image_url, discount_pct) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (product.name, product.category, product.price, product.unit, product.stock, product.image_url, product.discount_pct)
    )
    return {"message": "Product created successfully", "product_id": new_id}

@app.patch("/api/v1/catalog/products/{product_id}/stock")
def update_stock(product_id: int, update: StockUpdate):
    row = db.fetch_one("SELECT stock FROM products WHERE id = ?", (product_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Product not found.")
    current_stock = row[0]
    new_stock = current_stock + update.stock_delta
    if new_stock < 0:
        raise HTTPException(status_code=400, detail=f"Insufficient stock. Available: {current_stock}")
    
    db.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stock, product_id))
    return {"product_id": product_id, "previous_stock": current_stock, "current_stock": new_stock}
