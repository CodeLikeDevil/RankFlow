import asyncio
from datetime import timezone
from unittest.mock import patch

import pytest

from event_generator import _weighted_choice, build_id_pool, generate_events


def test_weighted_choice_returns_first_match():
    with patch("random.random", return_value=0.1):
        choice = _weighted_choice([("view", 0.75), ("click", 0.2), ("like", 0.05)])

    assert choice == "view"


def test_weighted_choice_falls_through_to_last_value():
    with patch("random.random", return_value=0.99):
        choice = _weighted_choice([("view", 0.2), ("click", 0.2), ("like", 0.2)])

    assert choice == "like"


def test_build_id_pool_creates_expected_sequence():
    assert build_id_pool("user", 3) == ["user_1", "user_2", "user_3"]


@pytest.mark.asyncio
async def test_generate_events_pushes_a_valid_event():
    queue = asyncio.Queue()

    with patch("event_generator.build_id_pool", side_effect=[["user_1"], ["item_1"]]), \
         patch("event_generator._weighted_choice", return_value="click"), \
         patch("event_generator.random.choice", side_effect=["user_1", "item_1"]):
        task = asyncio.create_task(generate_events(queue, qps=1000))
        event = await asyncio.wait_for(queue.get(), timeout=0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert event.user_id == "user_1"
    assert event.item_id == "item_1"
    assert event.interaction_type == "click"
    assert event.timestamp.tzinfo == timezone.utc
