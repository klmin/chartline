from app.core.cache import TtlCache


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_expires_after_ttl() -> None:
    clock = Clock()
    cache = TtlCache[str, int](ttl_seconds=10, clock=clock)
    cache.set("a", 1)

    clock.now = 9.9
    assert cache.get("a") == 1
    clock.now = 10
    assert cache.get("a") is None


def test_evicts_least_recently_used() -> None:
    cache = TtlCache[str, int](ttl_seconds=10, max_entries=2, clock=Clock())
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")
    cache.set("c", 3)

    assert (cache.get("a"), cache.get("b"), cache.get("c")) == (1, None, 3)
