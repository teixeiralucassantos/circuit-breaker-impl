"""The circuit breaker pattern - built from scratch - wraps calls
to an unreliable remote dependency so that once it's clearly
failing, callers stop hammering it (and waiting on its timeouts)
and instead fail fast, giving the dependency room to recover
before anyone tries it again.

## Three states, and what moves between them

- **CLOSED** (normal operation): calls pass through to the wrapped
  function. Each failure increments a counter; once it reaches
  `failure_threshold`, the breaker trips to OPEN.
- **OPEN** (fast-fail): calls are rejected immediately, without
  ever touching the wrapped function, until `reset_timeout` has
  elapsed since it tripped - the whole point of the pattern, since
  it means callers don't pile up waiting on a dependency that's
  already known to be down.
- **HALF_OPEN** (a single probe): once the timeout has elapsed, the
  *next* call is let through as a trial. If it succeeds, the
  breaker closes again and the failure counter resets; if it
  fails, the breaker reopens immediately (restarting the timeout)
  rather than letting a flood of calls rediscover the same failure.

## Why a single probe, not "wait and try again later"

Letting every call through the moment the timeout expires would
mean a still-broken dependency gets hit by the same traffic spike
that originally tripped the breaker - HALF_OPEN lets exactly one
call test the water, so recovery is detected with minimal load on
a dependency that may still be fragile.
"""

from __future__ import annotations

import time

__all__ = ["CircuitBreaker", "CircuitOpenError"]


class CircuitOpenError(Exception):
    """Raised when a call is rejected because the breaker is open."""


class CircuitBreaker:
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(self, failure_threshold: int = 5, reset_timeout: float = 30.0, clock=time.monotonic):
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._clock = clock
        self.state = self.CLOSED
        self.failure_count = 0
        self._opened_at = None

    def _maybe_transition_to_half_open(self) -> None:
        if self.state == self.OPEN and self._clock() - self._opened_at >= self.reset_timeout:
            self.state = self.HALF_OPEN

    def call(self, func, *args, **kwargs):
        self._maybe_transition_to_half_open()

        if self.state == self.OPEN:
            raise CircuitOpenError("circuit is open; call rejected without touching the dependency")

        try:
            result = func(*args, **kwargs)
        except Exception:
            self._record_failure()
            raise
        else:
            self._record_success()
            return result

    def _record_success(self) -> None:
        self.state = self.CLOSED
        self.failure_count = 0
        self._opened_at = None

    def _record_failure(self) -> None:
        if self.state == self.HALF_OPEN:
            self.state = self.OPEN
            self._opened_at = self._clock()
            return

        self.failure_count += 1
        if self.failure_count >= self.failure_threshold:
            self.state = self.OPEN
            self._opened_at = self._clock()
