import pytest

from circuit_breaker_impl import CircuitBreaker, CircuitOpenError


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def _failing_func():
    raise RuntimeError("dependency is down")


def _succeeding_func():
    return "ok"


class TestClosedState:
    def test_stays_closed_below_the_failure_threshold(self):
        breaker = CircuitBreaker(failure_threshold=5, reset_timeout=10, clock=FakeClock())
        for _ in range(4):
            with pytest.raises(RuntimeError):
                breaker.call(_failing_func)
        assert breaker.state == CircuitBreaker.CLOSED

    def test_trips_open_once_the_threshold_is_reached(self):
        breaker = CircuitBreaker(failure_threshold=3, reset_timeout=10, clock=FakeClock())
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(_failing_func)
        assert breaker.state == CircuitBreaker.OPEN

    def test_a_success_resets_the_failure_count(self):
        breaker = CircuitBreaker(failure_threshold=3, reset_timeout=10, clock=FakeClock())
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(_failing_func)
        breaker.call(_succeeding_func)
        assert breaker.failure_count == 0
        assert breaker.state == CircuitBreaker.CLOSED

        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(_failing_func)
        assert breaker.state == CircuitBreaker.CLOSED  # did not accumulate across the reset


class TestOpenState:
    def test_rejects_calls_without_touching_the_wrapped_function(self):
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=1, reset_timeout=10, clock=clock)
        with pytest.raises(RuntimeError):
            breaker.call(_failing_func)
        assert breaker.state == CircuitBreaker.OPEN

        called = []
        with pytest.raises(CircuitOpenError):
            breaker.call(lambda: called.append(1))
        assert called == []

    def test_stays_open_before_the_reset_timeout_elapses(self):
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=1, reset_timeout=10, clock=clock)
        with pytest.raises(RuntimeError):
            breaker.call(_failing_func)

        clock.advance(5)
        with pytest.raises(CircuitOpenError):
            breaker.call(_succeeding_func)


class TestHalfOpenState:
    def test_a_successful_trial_after_the_timeout_closes_the_circuit(self):
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=1, reset_timeout=10, clock=clock)
        with pytest.raises(RuntimeError):
            breaker.call(_failing_func)

        clock.advance(11)
        result = breaker.call(_succeeding_func)
        assert result == "ok"
        assert breaker.state == CircuitBreaker.CLOSED
        assert breaker.failure_count == 0

    def test_a_failed_trial_reopens_immediately_without_needing_the_full_threshold_again(self):
        """A key design property: once in HALF_OPEN, a single
        failure reopens the breaker right away - it must not take
        failure_threshold more failures to reopen, since that
        would let a flood of calls through to a dependency already
        known to be fragile."""
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=3, reset_timeout=10, clock=clock)
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(_failing_func)
        assert breaker.state == CircuitBreaker.OPEN

        clock.advance(11)
        with pytest.raises(RuntimeError):
            breaker.call(_failing_func)  # the half-open trial itself fails
        assert breaker.state == CircuitBreaker.OPEN

        # and it stays fast-failing again immediately, not needing more failures
        with pytest.raises(CircuitOpenError):
            breaker.call(_succeeding_func)
