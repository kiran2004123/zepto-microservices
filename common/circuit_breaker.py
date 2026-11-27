import time
import enum
from typing import Callable, Any
from fastapi import HTTPException, status
from common.config import CIRCUIT_BREAKER_FAILURE_THRESHOLD, CIRCUIT_BREAKER_RECOVERY_TIMEOUT

class CircuitState(str, enum.Enum):
    CLOSED = "CLOSED"      # Normal operation
    OPEN = "OPEN"          # Failing, fast-reject calls
    HALF_OPEN = "HALF_OPEN" # Testing if service recovered

class CircuitBreakerOpenException(HTTPException):
    def __init__(self, service_name: str):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service '{service_name}' is temporarily unavailable (Circuit Breaker OPEN). Graceful degradation active."
        )

class CircuitBreaker:
    """
    Implements Resilience & Fault Tolerance: Circuit Breaker Pattern.
    Prevents cascading failures when downstream microservices are failing.
    """
    def __init__(self, service_name: str, 
                 failure_threshold: int = CIRCUIT_BREAKER_FAILURE_THRESHOLD,
                 recovery_timeout: int = CIRCUIT_BREAKER_RECOVERY_TIMEOUT):
        self.service_name = service_name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0.0

    def call(self, func: Callable, *args, fallback: Callable = None, **kwargs) -> Any:
        now = time.time()

        # Check if recovery timeout elapsed in OPEN state
        if self.state == CircuitState.OPEN:
            if now - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
            else:
                if fallback:
                    return fallback()
                raise CircuitBreakerOpenException(self.service_name)

        try:
            result = func(*args, **kwargs)
            # Success in HALF_OPEN resets breaker
            if self.state == CircuitState.HALF_OPEN:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
            return result
        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = time.time()
            if self.failure_count >= self.failure_threshold:
                self.state = CircuitState.OPEN
            if fallback:
                return fallback()
            raise e
