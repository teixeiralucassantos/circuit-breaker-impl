# circuit-breaker-impl

The circuit breaker pattern - built entirely from scratch - wraps
calls to an unreliable dependency so that once it's clearly
failing, callers stop hammering it and instead fail fast, giving
it room to recover before anyone tries it again.

## Decisions worth knowing

- **Three states**: CLOSED (normal; failures accumulate toward a
  threshold), OPEN (fast-fail; calls are rejected without ever
  touching the wrapped function, until `reset_timeout` elapses),
  HALF_OPEN (a single probe call once the timeout has passed - a
  success closes the circuit and resets the failure count, a
  failure reopens it immediately).
- **Why a single probe, not "wait and try again"**: letting every
  call through the instant the timeout expires would mean a
  still-broken dependency gets hit by the same traffic spike that
  tripped the breaker in the first place. HALF_OPEN lets exactly
  one call test the water, so recovery is confirmed with minimal
  load on a dependency that may still be fragile.

## Usage

```python
from circuit_breaker_impl import CircuitBreaker, CircuitOpenError

breaker = CircuitBreaker(failure_threshold=5, reset_timeout=30)

try:
    result = breaker.call(call_flaky_dependency, arg1, arg2)
except CircuitOpenError:
    ...  # fail fast, the dependency is known to be down
except Exception:
    ...  # the call itself failed (and was counted toward tripping)
```

## Tests

`pytest` (7 tests, covering all three states and their
transitions) plus an end-to-end demo: a flaky fraud-check-API
scenario showing a full trip/fast-fail/recovery cycle, and a
second scenario where the recovery probe itself fails.

- `test_a_failed_trial_reopens_immediately_without_needing_the_full_threshold_again`
  is the strongest available correctness check - a single failure
  in HALF_OPEN must reopen the breaker right away rather than
  requiring `failure_threshold` more failures, which is the whole
  point of probing with just one call instead of letting traffic
  resume at full volume.

## Known limitations

- Single-threaded and not thread-safe - concurrent calls from
  multiple threads could race on `failure_count` and `state`
  without external locking.
- The clock is injectable (defaulting to `time.monotonic`) purely
  for deterministic testing; real usage should leave it at the
  default rather than supplying a custom one.
