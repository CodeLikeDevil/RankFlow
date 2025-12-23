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
