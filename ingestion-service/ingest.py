import asyncio
import json
import logging
import os
import random
from collections import defaultdict
from typing import List, Dict, Tuple

from tenacity import retry, stop_after_attempt, wait_exponential

from db import get_pool, close_pool
from redis_client import get_redis, close_redis
from event_generator import generate_events
from models import InteractionEvent

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("ingestion-service")

INTERACTION_WEIGHTS = {
    "view": float(os.getenv("WEIGHT_VIEW", "0.1")),
    "click": float(os.getenv("WEIGHT_CLICK", "1.0")),
    "like": float(os.getenv("WEIGHT_LIKE", "2.0")),
}

BATCH_SIZE = int(os.getenv("BATCH_SIZE", "50"))
FLUSH_INTERVAL = float(os.getenv("FLUSH_INTERVAL", "2.0"))
QPS = float(os.getenv("GENERATOR_QPS", "20"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "5"))


async def main() -> None:
    queue: asyncio.Queue[InteractionEvent] = asyncio.Queue(maxsize=BATCH_SIZE * 5)

    producer = asyncio.create_task(generate_events(queue, QPS))
    consumer = asyncio.create_task(consume(queue))

    logger.info("Ingestion service started", extra={"qps": QPS, "batch_size": BATCH_SIZE})

    try:
        await asyncio.gather(producer, consumer)
    except asyncio.CancelledError:
        logger.info("Shutdown signal received")
    finally:
        await close_pool()
        await close_redis()


async def consume(queue: asyncio.Queue[InteractionEvent]) -> None:
    while True:
        events: List[InteractionEvent] = []
        try:
            evt = await asyncio.wait_for(queue.get(), timeout=FLUSH_INTERVAL)
            events.append(evt)
        except asyncio.TimeoutError:
            pass

        while len(events) < BATCH_SIZE:
            try:
                evt = await asyncio.wait_for(queue.get(), timeout=FLUSH_INTERVAL)
                events.append(evt)
            except asyncio.TimeoutError:
                break

        if events:
            await process_with_retry(events)


@retry(stop=stop_after_attempt(MAX_RETRIES), wait=wait_exponential(multiplier=0.5, min=0.5, max=8))
async def process_with_retry(events: List[InteractionEvent]) -> None:
    await process_batch(events)


async def process_batch(events: List[InteractionEvent]) -> None:
    pool = await get_pool()
    redis = get_redis()

    users = {e.user_id for e in events}
    items = {e.item_id for e in events}

    popularity_deltas: Dict[str, float] = defaultdict(float)
    affinity_deltas: Dict[Tuple[str, str], float] = defaultdict(float)

    for event in events:
        weight = INTERACTION_WEIGHTS.get(event.interaction_type, 0.0)
        popularity_deltas[event.item_id] += weight
        affinity_deltas[(event.user_id, event.item_id)] += weight

    async with pool.acquire() as conn:
        async with conn.transaction():
            await _ensure_users(conn, users)
            await _ensure_items(conn, items)
            await _insert_events(conn, events)
            await _update_popularity(conn, popularity_deltas)
            await _update_affinity(conn, affinity_deltas)

    await _update_cache(redis, popularity_deltas, affinity_deltas)
    logger.info(
        "Processed batch",
        extra={"events": len(events), "unique_users": len(users), "unique_items": len(items)},
    )


async def _ensure_users(conn, users: set[str]) -> None:
    if not users:
        return
    await conn.executemany(
        "INSERT INTO users (user_id, name) VALUES ($1, $1) ON CONFLICT DO NOTHING",
        [(u,) for u in users],
    )


async def _ensure_items(conn, items: set[str]) -> None:
    if not items:
        return
    await conn.executemany(
        """
        INSERT INTO items (item_id, category, popularity_score, created_at)
        VALUES ($1, 'auto', 0, NOW())
        ON CONFLICT DO NOTHING
        """,
        [(i,) for i in items],
    )


async def _insert_events(conn, events: List[InteractionEvent]) -> None:
    await conn.executemany(
        """
        INSERT INTO user_item_history (event_id, user_id, item_id, interaction_type, timestamp)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (event_id) DO NOTHING
        """,
        [(str(e.event_id), e.user_id, e.item_id, e.interaction_type, e.timestamp) for e in events],
    )


async def _update_popularity(conn, deltas: Dict[str, float]) -> None:
    if not deltas:
        return
    await conn.executemany(
        "UPDATE items SET popularity_score = COALESCE(popularity_score, 0) + $1 WHERE item_id = $2",
        [(delta, item_id) for item_id, delta in deltas.items()],
    )


async def _update_affinity(conn, deltas: Dict[Tuple[str, str], float]) -> None:
    if not deltas:
        return
    await conn.executemany(
        """
        INSERT INTO user_item_affinity (user_id, item_id, interaction_score)
        VALUES ($1, $2, $3)
        ON CONFLICT (user_id, item_id) DO UPDATE
        SET interaction_score = user_item_affinity.interaction_score + EXCLUDED.interaction_score
        """,
        [(user, item, delta) for (user, item), delta in deltas.items()],
    )


async def _update_cache(redis, popularity_deltas: Dict[str, float], affinity_deltas: Dict[Tuple[str, str], float]) -> None:
    pipeline = redis.pipeline()
    for (user_id, item_id), affinity_delta in affinity_deltas.items():
        pop_delta = popularity_deltas.get(item_id, 0.0)
        key = f"features:{user_id}:{item_id}"
        cached = await redis.get(key)
        if cached:
            features = json.loads(cached)
        else:
            features = {
                "relevance": 0.5,
                "popularity": 0.0,
                "freshness": 1.0,
                "user_affinity": 0.0,
            }
        features["popularity"] = round(features.get("popularity", 0.0) + pop_delta, 4)
        features["user_affinity"] = round(features.get("user_affinity", 0.0) + affinity_delta, 4)
        ttl = random.randint(300, 900)
        pipeline.setex(key, ttl, json.dumps(features))
    await pipeline.execute()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Ingestion service stopped by user")
