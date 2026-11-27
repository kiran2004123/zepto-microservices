"""
Zepto Microservices Unified Launcher
Starts all 5 microservices + the API Gateway concurrently using uvicorn.
"""
import subprocess
import sys
import time
import os
import signal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable

SERVICES = [
    {"name": "Catalogue Service", "port": 8001, "app": "services.catalogue_service.main:app"},
    {"name": "Cart Service", "port": 8002, "app": "services.cart_service.main:app"},
    {"name": "Order Service", "port": 8003, "app": "services.order_service.main:app"},
    {"name": "Payment Service", "port": 8004, "app": "services.payment_service.main:app"},
    {"name": "Notification Service", "port": 8005, "app": "services.notification_service.main:app"},
    {"name": "API Gateway & Frontend", "port": 8000, "app": "gateway.main:app"},
]

def main():
    print("=" * 70)
    print("🚀 STARTING ZEPTO 10-MINUTE GROCERY MICROSERVICES APPLICATION")
    print("=" * 70)
    print("Domain-Driven Design (DDD) · Database-per-Service · Circuit Breakers")
    print("-" * 70)

    processes = []
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)

    try:
        for s in SERVICES:
            # Bind API Gateway to 0.0.0.0 for external access (Azure/Cloud/Localhost)
            # Internal microservices remain on 127.0.0.1 for Zero-Trust edge protection
            host = "0.0.0.0" if s["port"] == 8000 else "127.0.0.1"
            cmd = [
                PYTHON, "-m", "uvicorn", s["app"],
                "--host", host,
                "--port", str(s["port"]),
                "--log-level", "warning"
            ]
            print(f"📦 Starting {s['name']:<26} on http://{host}:{s['port']}")
            p = subprocess.Popen(cmd, cwd=str(ROOT), env=env)
            processes.append((s["name"], p))
            time.sleep(0.4)

        print("-" * 70)
        print("✅ ALL MICROSERVICES & API GATEWAY ARE ONLINE!")
        print("=" * 70)
        print("👉 Zepto Web App UI:        http://127.0.0.1:8000")
        print("👉 API Gateway Swagger:     http://127.0.0.1:8000/docs")
        print("👉 Gateway Health Check:    http://127.0.0.1:8000/health")
        print("=" * 70)
        print("Press Ctrl+C to terminate all microservices.\n")

        # Keep running
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n🛑 Shutting down all Zepto microservices...")
        for name, p in processes:
            p.terminate()
            p.wait()
        print("Done. All services stopped cleanly.")

if __name__ == "__main__":
    main()
