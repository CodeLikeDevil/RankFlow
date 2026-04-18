import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

import ingest
from models import InteractionEvent


def make_event(user_id="u1", item_id="i1", interaction_type="click"):
    return InteractionEvent(
        event_id=uuid4(),
        user_id=user_id,
        item_id=item_id,
        interaction_type=interaction_type,
        timestamp=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_process_batch_aggregates_and_calls_all_steps():
    events = [
        make_event("u1", "i1", "click"),
        make_event("u1", "i1", "like"),
        make_event("u2", "i2", "view"),
    ]

    conn = AsyncMock()
    transaction = AsyncMock()
    transaction.__aenter__.return_value = None
    transaction.__aexit__.return_value = None
    conn.transaction.return_value = transaction

    acquire_ctx = AsyncMock()
    acquire_ctx.__aenter__.return_value = conn
    acquire_ctx.__aexit__.return_value = None
    pool = MagicMock()
    pool.acquire.return_value = acquire_ctx

    redis = MagicMock()

    with patch("ingest.get_pool", AsyncMock(return_value=pool)), \
         patch("ingest.get_redis", return_value=redis), \
         patch("ingest._ensure_users", AsyncMock()) as ensure_users, \
         patch("ingest._ensure_items", AsyncMock()) as ensure_items, \
         patch("ingest._insert_events", AsyncMock()) as insert_events, \
         patch("ingest._update_popularity", AsyncMock()) as update_popularity, \
         patch("ingest._update_affinity", AsyncMock()) as update_affinity, \
         patch("ingest._update_cache", AsyncMock()) as update_cache:
        await ingest.process_batch(events)

    ensure_users.assert_awaited_once_with(conn, {"u1", "u2"})
    ensure_items.assert_awaited_once_with(conn, {"i1", "i2"})
    insert_events.assert_awaited_once_with(conn, events)
    update_popularity.assert_awaited_once_with(conn, {"i1": 3.0, "i2": 0.1})
    update_affinity.assert_awaited_once_with(conn, {("u1", "i1"): 3.0, ("u2", "i2"): 0.1})
    update_cache.assert_awaited_once_with(redis, {"i1": 3.0, "i2": 0.1}, {("u1", "i1"): 3.0, ("u2", "i2"): 0.1})


@pytest.mark.asyncio
async def test_update_cache_merges_existing_values_and_uses_defaults_for_miss():
    redis = MagicMock()
    redis.get = AsyncMock(side_effect=[
        json.dumps({"relevance": 0.2, "popularity": 1.0, "freshness": 0.9, "user_affinity": 0.5}),
        None,
    ])
    pipeline = MagicMock()
    pipeline.execute = AsyncMock()
    redis.pipeline.return_value = pipeline

    with patch("ingest.random.randint", return_value=600):
        await ingest._update_cache(
            redis,
            {"i1": 1.2, "i2": 0.1},
            {("u1", "i1"): 2.0, ("u2", "i2"): 0.1},
        )

    expected_first = json.dumps({
        "relevance": 0.2,
        "popularity": 2.2,
        "freshness": 0.9,
        "user_affinity": 2.5,
    })
    expected_second = json.dumps({
        "relevance": 0.5,
        "popularity": 0.1,
        "freshness": 1.0,
        "user_affinity": 0.1,
    })

    pipeline.setex.assert_any_call("features:u1:i1", 600, expected_first)
    pipeline.setex.assert_any_call("features:u2:i2", 600, expected_second)
    pipeline.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_ensure_users_is_noop_for_empty_input():
    conn = AsyncMock()
    await ingest._ensure_users(conn, set())
    conn.executemany.assert_not_called()


@pytest.mark.asyncio
async def test_ensure_items_is_noop_for_empty_input():
    conn = AsyncMock()
    await ingest._ensure_items(conn, set())
    conn.executemany.assert_not_called()


@pytest.mark.asyncio
async def test_update_popularity_is_noop_for_empty_deltas():
    conn = AsyncMock()
    await ingest._update_popularity(conn, {})
    conn.executemany.assert_not_called()


@pytest.mark.asyncio
async def test_update_affinity_is_noop_for_empty_deltas():
    conn = AsyncMock()
    await ingest._update_affinity(conn, {})
    conn.executemany.assert_not_called()
