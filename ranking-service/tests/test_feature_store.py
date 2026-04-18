import pytest
import json
from unittest.mock import MagicMock, patch
from feature_store import FeatureStore

@pytest.fixture
def mock_redis():
    with patch('redis.Redis') as mock:
        yield mock

@pytest.fixture
def mock_db():
    with patch('db.Database.get_connection') as mock_conn:
        yield mock_conn

def test_get_features_all_in_cache(mock_redis):
    # Setup Redis mock
    redis_instance = mock_redis.return_value
    pipeline = redis_instance.pipeline.return_value
    
    # Mock pipeline execution results
    # features:{user_id}:{item_id}
    cached_feature = json.dumps({"relevance": 0.8, "popularity": 0.5})
    pipeline.execute.return_value = [cached_feature, cached_feature]
    
    store = FeatureStore()
    features = store.get_features("u1", ["i1", "i2"])
    
    assert len(features) == 2
    assert features["i1"]["relevance"] == 0.8
    assert features["i2"]["popularity"] == 0.5
    
    # Verify pipeline was called
    assert pipeline.execute.called
    assert pipeline.get.call_count == 2


def test_get_features_uses_l1_cache_before_redis(mock_redis):
    redis_instance = mock_redis.return_value
    pipeline = redis_instance.pipeline.return_value
    pipeline.execute.return_value = []

    store = FeatureStore()
    store.l1_cache.set("u1:i1", {"relevance": 1.0, "popularity": 0.4})

    features = store.get_features("u1", ["i1"])

    assert features == {"i1": {"relevance": 1.0, "popularity": 0.4}}
    assert pipeline.get.call_count == 0


def test_get_features_deduplicates_item_ids(mock_redis, mock_db):
    redis_instance = mock_redis.return_value
    pipeline = redis_instance.pipeline.return_value
    pipeline.execute.return_value = [None]

    mock_conn = mock_db.return_value
    mock_cursor = mock_conn.cursor.return_value

    from datetime import datetime
    mock_cursor.fetchall.side_effect = [
        [("i1", 0.7, datetime.now())],
        [("i1", 1)]
    ]

    store = FeatureStore()
    features = store.get_features("u1", ["i1", "i1", "i1"])

    assert list(features.keys()) == ["i1"]
    assert pipeline.get.call_count == 1
    mock_cursor.execute.assert_any_call(
        "SELECT item_id, popularity_score, created_at FROM items WHERE item_id = ANY(%s)",
        (["i1"],)
    )

def test_get_features_fallback_to_db(mock_redis, mock_db):
    # Setup Redis mock to return None (cache miss)
    redis_instance = mock_redis.return_value
    pipeline = redis_instance.pipeline.return_value
    pipeline.execute.return_value = [None] # Cache miss for i1
    
    # Setup DB mock
    mock_conn = mock_db.return_value
    mock_cursor = mock_conn.cursor.return_value
    
    # Mock item fetch
    # item_id, popularity_score, created_at
    from datetime import datetime
    mock_cursor.fetchall.side_effect = [
        [("i1", 0.9, datetime.now())], # First query: items table
        [("i1", 5)] # Second query: user_item_history (count)
    ]
    
    store = FeatureStore()
    features = store.get_features("u1", ["i1"])
    
    assert "i1" in features
    assert features["i1"]["popularity"] == 0.9
    # Affinity should be min(1.0, 5 * 0.2) = 1.0
    assert features["i1"]["user_affinity"] == 1.0
    
    # Verify DB was queried
    assert mock_cursor.execute.call_count == 2
    
    # Verify cache update
    # The pipeline is used twice: once for get, once for setex
    assert pipeline.setex.called


def test_get_features_returns_empty_when_db_fetch_fails(mock_redis, mock_db):
    redis_instance = mock_redis.return_value
    pipeline = redis_instance.pipeline.return_value
    pipeline.execute.return_value = [None]

    mock_conn = mock_db.return_value
    mock_cursor = mock_conn.cursor.return_value
    mock_cursor.execute.side_effect = Exception("db failure")

    with patch('db.Database.return_connection') as mock_return_connection:
        store = FeatureStore()
        features = store.get_features("u1", ["i1"])

    assert features == {}
    assert mock_return_connection.called
