from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from pathlib import Path
import sys
import uuid
import time
import requests

# Ensure root is in python path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.database import Database
from common.config import NOTIFICATION_PORT, SERVICE_URLS
from common.event_bus import event_bus

app = FastAPI(
    title="Zepto Notification Microservice",
    description="Domain: Omnichannel Customer Alerts (SMS, Push, In-App) & Event-Driven Consumer",
    version="1.0.0"
)

DB_PATH = Path(__file__).resolve().parent / "data" / "notifications.db"
db = Database(DB_PATH)

def init_db():
    db.execute_script("""
        CREATE TABLE IF NOT EXISTS notifications (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'DELIVERED',
            created_at REAL NOT NULL
        );
    """)

init_db()

class NotificationSendPayload(BaseModel):
    user_id: str
    channel: str = "IN_APP" # SMS, PUSH, IN_APP
    title: str
    message: str

@app.get("/health")
def health():
    return {"service": "notification-service", "status": "UP", "database": "notifications.db (isolated)"}

@app.get("/api/v1/notifications")
def list_all_notifications():
    """Endpoint to view all notifications directly from notifications.db."""
    rows = db.fetch_all(
        "SELECT id, user_id, channel, title, message, status, created_at FROM notifications ORDER BY created_at DESC"
    )
    return [
        {
            "id": r[0],
            "user_id": r[1],
            "channel": r[2],
            "title": r[3],
            "message": r[4],
            "status": r[5],
            "created_at": r[6]
        }
        for r in rows
    ]

@app.post("/api/v1/notifications/send", status_code=status.HTTP_201_CREATED)
def send_notification(payload: NotificationSendPayload):
    notif_id = f"NOTIF-{uuid.uuid4().hex[:8].upper()}"
    now = time.time()
    db.execute("""
        INSERT INTO notifications (id, user_id, channel, title, message, status, created_at)
        VALUES (?, ?, ?, ?, ?, 'DELIVERED', ?)
    """, (notif_id, payload.user_id, payload.channel, payload.title, payload.message, now))

    return {
        "notification_id": notif_id,
        "status": "DELIVERED",
        "channel": payload.channel,
        "message": "Notification dispatched."
    }

@app.get("/api/v1/notifications/user/{user_id}")
def get_user_notifications(user_id: str):
    rows = db.fetch_all(
        "SELECT id, channel, title, message, status, created_at FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 20",
        (user_id,)
    )
    return [
        {
            "id": r[0],
            "channel": r[1],
            "title": r[2],
            "message": r[3],
            "status": r[4],
            "created_at": r[5]
        }
        for r in rows
    ]

@app.post("/api/v1/notifications/process-events")
def process_pending_events():
    """
    Background worker endpoint: consumes domain events from EventBus (Eventual Consistency).
    """
    events = event_bus.fetch_pending()
    processed_count = 0
    now = time.time()

    for event in events:
        topic = event["topic"]
        payload = event["payload"]
        user_id = payload.get("user_id", "guest_user")
        
        if topic == "order.created":
            notif_id = f"NOTIF-{uuid.uuid4().hex[:8].upper()}"
            title = "⚡ Order Confirmed (Zepto 10-Min Delivery)!"
            msg = f"Your order #{payload['order_id']} for \u20b9{payload['amount']} is placed. Our rider is picking your items!"
            db.execute("""
                INSERT INTO notifications (id, user_id, channel, title, message, status, created_at)
                VALUES (?, ?, 'PUSH', ?, ?, 'DELIVERED', ?)
            """, (notif_id, user_id, title, msg, now))
            processed_count += 1
            
        elif topic == "payment.completed":
            notif_id = f"NOTIF-{uuid.uuid4().hex[:8].upper()}"
            title = "💳 Payment Successful"
            msg = f"Payment of \u20b9{payload['amount']} for order #{payload['order_id']} was captured (Ref: {payload['txn_ref']})."
            db.execute("""
                INSERT INTO notifications (id, user_id, channel, title, message, status, created_at)
                VALUES (?, ?, 'SMS', ?, ?, 'DELIVERED', ?)
            """, (notif_id, user_id, title, msg, now))
            processed_count += 1

        elif topic == "order.status_updated":
            notif_id = f"NOTIF-{uuid.uuid4().hex[:8].upper()}"
            title = f"📦 Order Status: {payload['new_status']}"
            msg = f"Order #{payload['order_id']} is now marked as {payload['new_status']}."
            db.execute("""
                INSERT INTO notifications (id, user_id, channel, title, message, status, created_at)
                VALUES (?, ?, 'IN_APP', ?, ?, 'DELIVERED', ?)
            """, (notif_id, user_id, title, msg, now))
            processed_count += 1

        # Mark event processed
        event_bus.mark_processed(event["id"])

    return {"message": "Processed events successfully", "processed_count": processed_count}
