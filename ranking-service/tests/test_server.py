import pytest
import json
from unittest.mock import MagicMock, patch
import grpc
from server import RankingService
import ranking_pb2

@pytest.fixture
def mock_dependencies():
    with patch('server.FeatureStore') as MockFeatureStore, \
         patch('server.Ranker') as MockRanker, \
         patch('redis.Redis') as MockRedis:
        yield MockFeatureStore, MockRanker, MockRedis

def test_rank_service_cache_hit(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    
    # Setup Redis Cache Hit
    redis_instance = MockRedis.return_value
    cached_response = json.dumps([
        {"item_id": "i1", "score": 0.9, "rank": 1}
    ])
    redis_instance.get.return_value = cached_response
    
    service = RankingService()
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1"], algorithm="default")
    context = MagicMock()
    
    response = service.Rank(request, context)
    
    assert len(response.ranked_items) == 1
    assert response.ranked_items[0].item_id == "i1"
    assert response.ranked_items[0].score == 0.9
    
    # Verify FeatureStore was NOT called
    assert not service.feature_store.get_features.called

def test_rank_service_cache_miss(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    
    # Setup Redis Cache Miss
    redis_instance = MockRedis.return_value
    redis_instance.get.return_value = None
    
    # Setup FeatureStore
    feature_store_instance = MockFeatureStore.return_value
    feature_store_instance.get_features.return_value = {"i1": {"relevance": 1.0}}
    
    # Setup Ranker
    ranker_instance = MockRanker.return_value
    ranker_instance.rank_items.return_value = [
        {"item_id": "i1", "score": 0.5, "rank": 1}
    ]
    
    service = RankingService()
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1"], algorithm="default")
    context = MagicMock()
    
    response = service.Rank(request, context)
    
    assert len(response.ranked_items) == 1
    assert response.ranked_items[0].score == 0.5
    
    # Verify FeatureStore and Ranker were called
    assert service.feature_store.get_features.called
    assert service.ranker.rank_items.called
    
    # Verify Cache Update
    assert redis_instance.setex.called
