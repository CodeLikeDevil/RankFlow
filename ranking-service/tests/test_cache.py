from unittest.mock import patch

from cache import TTLCache


def test_ttl_cache_returns_value_before_expiry():
    cache = TTLCache(max_size=2, ttl_seconds=10)

    with patch("cache.time.time", return_value=100):
        cache.set("a", 1)

    with patch("cache.time.time", return_value=105):
        assert cache.get("a") == 1


def test_ttl_cache_returns_none_after_expiry():
    cache = TTLCache(max_size=2, ttl_seconds=10)

    with patch("cache.time.time", return_value=100):
        cache.set("a", 1)

    with patch("cache.time.time", return_value=111):
        assert cache.get("a") is None


def test_ttl_cache_evicts_oldest_item_when_capacity_is_exceeded():
    cache = TTLCache(max_size=2, ttl_seconds=10)

    with patch("cache.time.time", return_value=100):
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)

    with patch("cache.time.time", return_value=101):
        assert cache.get("a") is None
        assert cache.get("b") == 2
        assert cache.get("c") == 3
