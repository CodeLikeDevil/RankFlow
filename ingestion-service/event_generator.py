import asyncio
import os
import random
from datetime import datetime, timezone
from uuid import uuid4
from typing import Sequence
from models import InteractionEvent

INTERACTION_WEIGHTS = [
    ("view", 0.75),
    ("click", 0.18),
    ("like", 0.07),
]


def _weighted_choice(weights: Sequence[tuple[str, float]]) -> str:
    rnd = random.random()
    cumulative = 0.0
    for value, weight in weights:
        cumulative += weight
        if rnd <= cumulative:
            return value
    return weights[-1][0]


def build_id_pool(prefix: str, count: int) -> list[str]:
    return [f"{prefix}_{i}" for i in range(1, count + 1)]


async def generate_events(queue: asyncio.Queue, qps: float) -> None:
    user_count = int(os.getenv("GENERATOR_USER_COUNT", "100"))
    item_count = int(os.getenv("GENERATOR_ITEM_COUNT", "200"))
    users = build_id_pool("user", user_count)
    items = build_id_pool("item", item_count)

    period = 1 / qps if qps > 0 else 0.1

    while True:
        user_id = random.choice(users)
        item_id = random.choice(items)
        interaction = _weighted_choice(INTERACTION_WEIGHTS)
        event = InteractionEvent(
            event_id=uuid4(),
            user_id=user_id,
            item_id=item_id,
            interaction_type=interaction,
            timestamp=datetime.now(timezone.utc),
        )
        await queue.put(event)
        await asyncio.sleep(period)
