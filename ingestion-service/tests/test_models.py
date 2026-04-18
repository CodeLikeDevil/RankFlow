from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from models import InteractionEvent


def test_interaction_event_accepts_valid_payload():
    event = InteractionEvent(
        event_id=uuid4(),
        user_id="user_1",
        item_id="item_1",
        interaction_type="view",
        timestamp=datetime.now(timezone.utc),
    )

    assert event.user_id == "user_1"
    assert event.item_id == "item_1"


def test_interaction_event_rejects_extra_fields():
    with pytest.raises(ValidationError):
        InteractionEvent(
            event_id=uuid4(),
            user_id="user_1",
            item_id="item_1",
            interaction_type="view",
            timestamp=datetime.now(timezone.utc),
            unexpected="field",
        )
