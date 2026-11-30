"""The in-memory rate-limit store, driven by a clock the test moves by hand: no waiting."""

from app.core.rate_limit import SWEEP_SECONDS, InMemoryStore


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


async def test_hits_are_counted_per_key():
    store = InMemoryStore(clock=FakeClock())

    assert [await store.hit("a", 60) for _ in range(3)] == [1, 2, 3]
    assert await store.hit("b", 60) == 1  # another key has its own window


async def test_the_window_ends_and_counting_starts_again():
    clock = FakeClock()
    store = InMemoryStore(clock=clock)
    await store.hit("a", 60)
    await store.hit("a", 60)

    clock.advance(59)
    assert await store.hit("a", 60) == 3  # still the first window

    clock.advance(1)
    assert await store.hit("a", 60) == 1  # exactly at the end: a new window


async def test_ttl_counts_down_and_stops_at_zero():
    clock = FakeClock()
    store = InMemoryStore(clock=clock)
    await store.hit("a", 60)

    assert await store.ttl("a") == 60
    clock.advance(10.5)
    assert await store.ttl("a") == 50  # rounded up: never tells a client to retry too early
    clock.advance(100)
    assert await store.ttl("a") == 0
    assert await store.ttl("never-seen") == 0


async def test_expired_windows_are_swept_so_memory_does_not_grow():
    clock = FakeClock()
    store = InMemoryStore(clock=clock)
    for number in range(100):
        await store.hit(f"client-{number}", 10)
    assert len(store.windows) == 100

    clock.advance(SWEEP_SECONDS + 1)  # every window has ended, and the sweep is due
    await store.hit("newcomer", 10)

    assert list(store.windows) == ["newcomer"]


async def test_a_window_still_running_survives_the_sweep():
    clock = FakeClock()
    store = InMemoryStore(clock=clock)
    await store.hit("long", 3600)
    await store.hit("short", 1)

    clock.advance(SWEEP_SECONDS + 1)
    await store.hit("trigger", 10)

    assert set(store.windows) == {"long", "trigger"}
