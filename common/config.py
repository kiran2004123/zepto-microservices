import os
from pathlib import Path

# Base project root
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env manually if python-dotenv is not installed
env_file = BASE_DIR / ".env"
if env_file.exists():
    with open(env_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8000"))
CATALOGUE_PORT = int(os.getenv("CATALOGUE_PORT", "8001"))
CART_PORT = int(os.getenv("CART_PORT", "8002"))
ORDER_PORT = int(os.getenv("ORDER_PORT", "8003"))
PAYMENT_PORT = int(os.getenv("PAYMENT_PORT", "8004"))
NOTIFICATION_PORT = int(os.getenv("NOTIFICATION_PORT", "8005"))

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "zepto-super-secret-key-2026-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
TOKEN_EXPIRATION_HOURS = int(os.getenv("TOKEN_EXPIRATION_HOURS", "24"))

CIRCUIT_BREAKER_FAILURE_THRESHOLD = int(os.getenv("CIRCUIT_BREAKER_FAILURE_THRESHOLD", "3"))
CIRCUIT_BREAKER_RECOVERY_TIMEOUT = int(os.getenv("CIRCUIT_BREAKER_RECOVERY_TIMEOUT", "10"))

SERVICE_URLS = {
    "catalogue": f"http://127.0.0.1:{CATALOGUE_PORT}",
    "cart": f"http://127.0.0.1:{CART_PORT}",
    "orders": f"http://127.0.0.1:{ORDER_PORT}",
    "payments": f"http://127.0.0.1:{PAYMENT_PORT}",
    "notifications": f"http://127.0.0.1:{NOTIFICATION_PORT}",
}
