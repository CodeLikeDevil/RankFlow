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


def test_rank_service_l1_cache_hit_skips_redis_and_feature_lookup(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    service = RankingService()
    service.l1_cache.set(
        service._cache_key("u1", ["i1"], "default"),
        [{"item_id": "i1", "score": 0.91, "rank": 1}]
    )
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1"], algorithm="default")
    context = MagicMock()
    context.invocation_metadata.return_value = []

    response = service.Rank(request, context)

    assert response.ranked_items[0].score == 0.91
    assert not service.feature_store.get_features.called
    assert not service.redis_client.get.called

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


def test_rank_service_redis_cache_hit_populates_l1(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    redis_instance = MockRedis.return_value
    redis_instance.get.return_value = json.dumps([
        {"item_id": "i1", "score": 0.9, "rank": 1}
    ])

    service = RankingService()
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1"], algorithm="default")
    context = MagicMock()
    context.invocation_metadata.return_value = []

    response = service.Rank(request, context)

    assert response.ranked_items[0].item_id == "i1"
    assert service.l1_cache.get(service._cache_key("u1", ["i1"], "default")) is not None
    assert not service.feature_store.get_features.called


def test_rank_service_falls_back_to_stale_cache_on_ranking_failure(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    redis_instance = MockRedis.return_value
    redis_instance.get.side_effect = [
        None,
        json.dumps([{"item_id": "i-stale", "score": 0.7, "rank": 1}])
    ]

    feature_store_instance = MockFeatureStore.return_value
    feature_store_instance.get_features.return_value = {"i1": {"relevance": 1.0}}

    ranker_instance = MockRanker.return_value
    ranker_instance.rank_items.side_effect = RuntimeError("ranking failed")

    service = RankingService()
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1"], algorithm="default")
    context = MagicMock()
    context.invocation_metadata.return_value = []

    response = service.Rank(request, context)

    assert response.ranked_items[0].item_id == "i-stale"
    context.abort.assert_not_called()


def test_rank_service_aborts_when_ranking_fails_without_stale_cache(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    redis_instance = MockRedis.return_value
    redis_instance.get.side_effect = [None, None]

    feature_store_instance = MockFeatureStore.return_value
    feature_store_instance.get_features.return_value = {"i1": {"relevance": 1.0}}

    ranker_instance = MockRanker.return_value
    ranker_instance.rank_items.side_effect = RuntimeError("ranking failed")

    service = RankingService()
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1"], algorithm="default")
    context = MagicMock()
    context.invocation_metadata.return_value = []

    service.Rank(request, context)

    context.abort.assert_called_once_with(grpc.StatusCode.INTERNAL, "Internal error ranking items")


def test_rank_service_deduplicates_repeated_item_ids(mock_dependencies):
    MockFeatureStore, MockRanker, MockRedis = mock_dependencies
    redis_instance = MockRedis.return_value
    redis_instance.get.return_value = None

    feature_store_instance = MockFeatureStore.return_value
    feature_store_instance.get_features.return_value = {"i1": {"relevance": 1.0}}

    ranker_instance = MockRanker.return_value
    ranker_instance.rank_items.return_value = [{"item_id": "i1", "score": 0.5, "rank": 1}]

    service = RankingService()
    request = ranking_pb2.RankRequest(user_id="u1", item_ids=["i1", "i1", "i1"], algorithm="default")
    context = MagicMock()
    context.invocation_metadata.return_value = []

    service.Rank(request, context)

    feature_store_instance.get_features.assert_called_once_with("u1", ["i1"])
