import pytest

from study_buddy.api.ratelimit import InMemoryRateLimiter, RedisRateLimiter, build_rate_limiter


async def test_in_memory_limit_per_key() -> None:
    rl = InMemoryRateLimiter(2)
    assert [await rl.allow("a") for _ in range(3)] == [True, True, False]
    assert await rl.allow("b")  # other clients are unaffected


async def test_redis_limiter_is_shared_between_replicas() -> None:
    fakeredis = pytest.importorskip("fakeredis")
    server = fakeredis.FakeServer()
    replica_1 = RedisRateLimiter(fakeredis.FakeAsyncRedis(server=server), 3)
    replica_2 = RedisRateLimiter(fakeredis.FakeAsyncRedis(server=server), 3)
    first = [await replica_1.allow("ip"), await replica_2.allow("ip"), await replica_1.allow("ip")]
    assert first == [True, True, True]
    assert await replica_2.allow("ip") is False  # the budget is global, not per process


async def test_redis_limiter_fails_open_when_redis_is_down() -> None:
    class Broken:
        async def incr(self, *_: object) -> int:
            raise ConnectionError("down")

    assert await RedisRateLimiter(Broken(), 1).allow("ip") is True


def test_factory_falls_back_to_memory_without_url() -> None:
    assert isinstance(build_rate_limiter(None, 5), InMemoryRateLimiter)
