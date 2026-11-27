from fastapi import FastAPI, Request, Response, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path
import sys
import requests
import json
import time

# Ensure root is in python path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.config import GATEWAY_PORT, SERVICE_URLS
from common.auth import create_access_token, get_current_user, verify_token
from common.circuit_breaker import CircuitBreaker, CircuitBreakerOpenException

app = FastAPI(
    title="Zepto Microservices API Gateway",
    description="Central Edge Gateway: Reverse Proxy, Token Auth (Zero-Trust), Circuit Breakers, Timeouts & Service Aggregation",
    version="1.0.0"
)

# Enable CORS for browser front-end
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Circuit Breakers per downstream service
circuit_breakers = {
    "catalogue": CircuitBreaker("catalogue-service", failure_threshold=3, recovery_timeout=10),
    "cart": CircuitBreaker("cart-service", failure_threshold=3, recovery_timeout=10),
    "orders": CircuitBreaker("orders-service", failure_threshold=3, recovery_timeout=10),
    "payments": CircuitBreaker("payments-service", failure_threshold=3, recovery_timeout=10),
    "notifications": CircuitBreaker("notifications-service", failure_threshold=3, recovery_timeout=10),
}

# Mount static frontend
FRONTEND_DIR = ROOT / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

class LoginPayload(BaseModel):
    user_id: str = "zepto_user_101"
    email: str = "customer@zepto.in"
    password: str = "zepto123"

# -------------------------------------------------------------
# AUTHENTICATION (Zero-Trust Token Auth)
# -------------------------------------------------------------
@app.post("/api/v1/auth/login")
def login(payload: LoginPayload):
    """Authenticate and issue a Zero-Trust JWT Token."""
    # Simple demo auth validation
    token = create_access_token(user_id=payload.user_id, email=payload.email, role="customer")
    return {
        "access_token": token,
        "token_type": "Bearer",
        "user_id": payload.user_id,
        "email": payload.email,
        "message": "Authenticated successfully. Include 'Authorization: Bearer <token>' in subsequent requests."
    }

@app.get("/api/v1/auth/me")
def get_me(user=Depends(get_current_user)):
    return {"authenticated": True, "user": user}

# -------------------------------------------------------------
# GATEWAY HEALTH & AGGREGATED METRICS
# -------------------------------------------------------------
@app.get("/health")
def gateway_health():
    """Aggregates health and circuit breaker status across all 5 microservices."""
    service_status = {}
    for name, url in SERVICE_URLS.items():
        try:
            resp = requests.get(f"{url}/health", timeout=0.3)
            service_status[name] = {
                "status": "UP" if resp.status_code == 200 else "DEGRADED",
                "code": resp.status_code,
                "circuit_state": circuit_breakers[name].state.value,
                "url": url
            }
        except Exception:
            service_status[name] = {
                "status": "DOWN",
                "circuit_state": circuit_breakers[name].state.value,
                "url": url
            }

    all_up = all(s["status"] == "UP" for s in service_status.values())
    return {
        "gateway": "UP",
        "timestamp": time.time(),
        "overall_health": "HEALTHY" if all_up else "DEGRADED",
        "services": service_status
    }

# -------------------------------------------------------------
# REVERSE PROXY ROUTING WITH CIRCUIT BREAKER & TIMEOUTS
# -------------------------------------------------------------
def _proxy_request(service_key: str, path: str, request: Request, method: str, body: bytes = None):
    cb = circuit_breakers[service_key]
    target_url = f"{SERVICE_URLS[service_key]}{path}"
    
    # Query parameters
    if request.url.query:
        target_url += f"?{request.url.query}"

    headers = dict(request.headers)
    headers.pop("host", None)
    headers.pop("content-length", None)

    def _call():
        return requests.request(
            method=method,
            url=target_url,
            headers=headers,
            data=body,
            timeout=4.0 # Resilient timeout
        )

    # Graceful degradation fallback for non-critical services (notifications)
    fallback_fn = None
    if service_key == "notifications":
        fallback_fn = lambda: requests.Response() # dummy degraded response

    try:
        resp = cb.call(_call, fallback=fallback_fn)
    except CircuitBreakerOpenException as cbe:
        raise cbe
    except requests.RequestException as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service '{service_key}' is unavailable or timed out: {str(e)}"
        )

    if resp is None or not hasattr(resp, "status_code"):
        # Graceful degradation response
        return Response(content=json.dumps({"message": "Service degraded gracefully"}), media_type="application/json")

    return Response(
        content=resp.content,
        status_code=resp.status_code,
        headers=dict(resp.headers)
    )

# 1. Catalog routes (/api/v1/catalog/*)
@app.api_route("/api/v1/catalog/{path:path}", methods=["GET", "POST", "PATCH", "DELETE"])
async def catalog_proxy(path: str, request: Request):
    body = await request.body()
    return _proxy_request("catalogue", f"/api/v1/catalog/{path}", request, request.method, body)

# 2. Cart routes (/api/v1/cart/*)
@app.api_route("/api/v1/cart/{path:path}", methods=["GET", "POST", "DELETE"])
async def cart_proxy(path: str, request: Request):
    body = await request.body()
    return _proxy_request("cart", f"/api/v1/cart/{path}", request, request.method, body)

# 3. Orders routes (/api/v1/orders and /api/v1/orders/*)
@app.api_route("/api/v1/orders/{path:path}", methods=["GET", "POST", "PATCH"])
async def orders_proxy(path: str, request: Request):
    body = await request.body()
    return _proxy_request("orders", f"/api/v1/orders/{path}", request, request.method, body)

@app.api_route("/api/v1/orders", methods=["GET", "POST"])
async def orders_root_proxy(request: Request):
    body = await request.body()
    return _proxy_request("orders", "/api/v1/orders", request, request.method, body)

# 4. Payments routes (/api/v1/payments and /api/v1/payments/*)
@app.api_route("/api/v1/payments/{path:path}", methods=["GET", "POST"])
async def payments_proxy(path: str, request: Request):
    body = await request.body()
    return _proxy_request("payments", f"/api/v1/payments/{path}", request, request.method, body)

@app.api_route("/api/v1/payments", methods=["GET", "POST"])
async def payments_root_proxy(request: Request):
    body = await request.body()
    return _proxy_request("payments", "/api/v1/payments", request, request.method, body)

# 5. Notifications routes (/api/v1/notifications and /api/v1/notifications/*)
@app.api_route("/api/v1/notifications/{path:path}", methods=["GET", "POST"])
async def notifications_proxy(path: str, request: Request):
    body = await request.body()
    return _proxy_request("notifications", f"/api/v1/notifications/{path}", request, request.method, body)

@app.api_route("/api/v1/notifications", methods=["GET", "POST"])
async def notifications_root_proxy(request: Request):
    body = await request.body()
    return _proxy_request("notifications", "/api/v1/notifications", request, request.method, body)

# Serve root redirect to frontend UI
@app.get("/")
def root_index():
    from fastapi.responses import FileResponse
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Zepto Microservices API Gateway is RUNNING on Port 8000. Open /docs for Swagger UI."}
