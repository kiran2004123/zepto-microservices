from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from pathlib import Path
import sys
import uuid
import time

# Ensure root is in python path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.database import Database
from common.config import PAYMENT_PORT
from common.event_bus import event_bus
from common.circuit_breaker import CircuitBreaker

app = FastAPI(
    title="Zepto Payments Microservice",
    description="Domain: Payment Processing, Gateway Circuit Breakers & Transaction Ledger",
    version="1.0.0"
)

DB_PATH = Path(__file__).resolve().parent / "data" / "payments.db"
db = Database(DB_PATH)

# Circuit breaker for payment gateway
payment_gateway_breaker = CircuitBreaker("mock-bank-gateway", failure_threshold=3, recovery_timeout=8)

def init_db():
    db.execute_script("""
        CREATE TABLE IF NOT EXISTS payments (
            id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            amount REAL NOT NULL,
            payment_method TEXT NOT NULL,
            status TEXT NOT NULL,
            transaction_ref TEXT NOT NULL,
            created_at REAL NOT NULL
        );
    """)

init_db()

class PaymentChargePayload(BaseModel):
    order_id: str
    user_id: str
    amount: float = Field(gt=0)
    payment_method: str = "UPI" # UPI, Card, NetBanking, COD
    simulate_failure: bool = False

@app.get("/health")
def health():
    return {
        "service": "payment-service",
        "status": "UP",
        "database": "payments.db (isolated)",
        "gateway_circuit_state": payment_gateway_breaker.state.value
    }

@app.get("/api/v1/payments")
def list_all_payments():
    """Endpoint to view all payments directly from payments.db."""
    rows = db.fetch_all(
        "SELECT id, order_id, user_id, amount, payment_method, status, transaction_ref, created_at FROM payments ORDER BY created_at DESC"
    )
    return [
        {
            "payment_id": r[0],
            "order_id": r[1],
            "user_id": r[2],
            "amount": r[3],
            "payment_method": r[4],
            "status": r[5],
            "transaction_ref": r[6],
            "created_at": r[7]
        }
        for r in rows
    ]

def _execute_payment_gateway_charge(payload: PaymentChargePayload):
    """Simulates external banking gateway with circuit breaker."""
    if payload.simulate_failure:
        raise RuntimeError("Bank gateway timeout: External payment provider rejected transaction.")
    return f"TXN-{uuid.uuid4().hex[:12].upper()}"

@app.post("/api/v1/payments/charge", status_code=status.HTTP_201_CREATED)
def charge_payment(payload: PaymentChargePayload):
    payment_id = f"PAY-{uuid.uuid4().hex[:8].upper()}"
    now = time.time()

    # Call external gateway protected by Circuit Breaker
    try:
        txn_ref = payment_gateway_breaker.call(
            _execute_payment_gateway_charge,
            payload
        )
        payment_status = "SUCCESS"
    except Exception as e:
        payment_status = "FAILED"
        txn_ref = "FAILED-GATEWAY-ERROR"
        # Record failed attempt
        db.execute("""
            INSERT INTO payments (id, order_id, user_id, amount, payment_method, status, transaction_ref, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (payment_id, payload.order_id, payload.user_id, payload.amount, payload.payment_method, payment_status, txn_ref, now))
        
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Payment processing failed: {str(e)}"
        )

    # Record successful transaction in isolated payments.db
    db.execute("""
        INSERT INTO payments (id, order_id, user_id, amount, payment_method, status, transaction_ref, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (payment_id, payload.order_id, payload.user_id, payload.amount, payload.payment_method, payment_status, txn_ref, now))

    # Publish async event to notify downstream services
    event_bus.publish("payment.completed", {
        "payment_id": payment_id,
        "order_id": payload.order_id,
        "user_id": payload.user_id,
        "amount": payload.amount,
        "status": "SUCCESS",
        "txn_ref": txn_ref
    })

    return {
        "payment_id": payment_id,
        "order_id": payload.order_id,
        "status": "SUCCESS",
        "transaction_ref": txn_ref,
        "amount": payload.amount,
        "message": "Payment captured successfully."
    }

@app.get("/api/v1/payments/{payment_id}")
def get_payment(payment_id: str):
    row = db.fetch_one(
        "SELECT id, order_id, user_id, amount, payment_method, status, transaction_ref, created_at FROM payments WHERE id = ?",
        (payment_id,)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Payment record not found.")
    return {
        "payment_id": row[0],
        "order_id": row[1],
        "user_id": row[2],
        "amount": row[3],
        "payment_method": row[4],
        "status": row[5],
        "transaction_ref": row[6],
        "created_at": row[7]
    }

@app.get("/api/v1/payments/order/{order_id}")
def get_payment_by_order(order_id: str):
    row = db.fetch_one(
        "SELECT id, order_id, user_id, amount, payment_method, status, transaction_ref, created_at FROM payments WHERE order_id = ? ORDER BY created_at DESC",
        (order_id,)
    )
    if not row:
        raise HTTPException(status_code=404, detail="No payment found for this order.")
    return {
        "payment_id": row[0],
        "order_id": row[1],
        "user_id": row[2],
        "amount": row[3],
        "payment_method": row[4],
        "status": row[5],
        "transaction_ref": row[6],
        "created_at": row[7]
    }
