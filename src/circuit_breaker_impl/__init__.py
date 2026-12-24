"""Circuit breaker pattern for fault tolerance, built from scratch."""

from .circuit_breaker import CircuitBreaker, CircuitOpenError

__version__ = "0.1.0"

__all__ = ["CircuitBreaker", "CircuitOpenError"]
