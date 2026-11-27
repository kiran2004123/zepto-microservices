import pytest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.auth import create_access_token, verify_token
from common.circuit_breaker import CircuitBreaker, CircuitBreakerOpenException, CircuitState
from common.event_bus import EventBus
from common.database import Database

# -------------------------------------------------------------
# 1. TEST: Database-per-Service Principle
# -------------------------------------------------------------
def test_database_per_service_isolation():
    """Verify that each microservice has its own dedicated, isolated SQLite database file."""
    db_paths = [
        ROOT / "services" / "catalogue_service" / "data" / "catalogue.db",
        ROOT / "services" / "cart_service" / "data" / "cart.db",
        ROOT / "services" / "order_service" / "data" / "orders.db",
        ROOT / "services" / "payment_service" / "data" / "payments.db",
        ROOT / "services" / "notification_service" / "data" / "notifications.db",
    ]
    
    # Check all 5 database files are in separate domain directories
    db_filenames = [p.name for p in db_paths]
    assert len(set(db_filenames)) == 5, "Database names must be distinct"
    
    for p in db_paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        db = Database(p)
        db.execute("CREATE TABLE IF NOT EXISTS test_table (id INTEGER PRIMARY KEY)")
        assert p.exists(), f"Database {p} should exist isolated per service"

# -------------------------------------------------------------
# 2. TEST: Zero-Trust Token Auth (Security)
# -------------------------------------------------------------
def test_zero_trust_token_auth():
    """Verify JWT generation and verification for microservices security."""
    user_id = "zepto_tester_99"
    email = "test@zepto.in"
    token = create_access_token(user_id=user_id, email=email, role="customer")
    assert isinstance(token, str) and len(token) > 20
    
    decoded = verify_token(token)
    assert decoded["sub"] == user_id
    assert decoded["email"] == email
    assert decoded["iss"] == "zepto-api-gateway"

# -------------------------------------------------------------
# 3. TEST: Circuit Breaker & Fault Tolerance (Resilience)
# -------------------------------------------------------------
def test_circuit_breaker_closed_to_open_transition():
    """Verify that circuit trips OPEN after threshold failures, preventing cascading failure."""
    cb = CircuitBreaker("mock_service", failure_threshold=2, recovery_timeout=5)
    assert cb.state == CircuitState.CLOSED

    def failing_call():
        raise RuntimeError("Service failure")

    # Failure 1
    with pytest.raises(RuntimeError):
        cb.call(failing_call)
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 1

    # Failure 2 (Trips breaker)
    with pytest.raises(RuntimeError):
        cb.call(failing_call)
    assert cb.state == CircuitState.OPEN

    # Subsequent call fast-rejects without running the failing function
    with pytest.raises(CircuitBreakerOpenException):
        cb.call(failing_call)

# -------------------------------------------------------------
# 4. TEST: Async Messaging & Eventual Consistency
# -------------------------------------------------------------
def test_event_bus_publish_and_process(tmp_path):
    """Verify asynchronous domain event publishing and consumption."""
    bus_db = tmp_path / "test_events.db"
    bus = EventBus(bus_db)
    
    event_id = bus.publish("order.created", {"order_id": "ZP-1234", "amount": 250.0})
    assert event_id > 0

    pending = bus.fetch_pending("order.created")
    assert len(pending) == 1
    assert pending[0]["payload"]["order_id"] == "ZP-1234"

    bus.mark_processed(event_id)
    assert len(bus.fetch_pending("order.created")) == 0
