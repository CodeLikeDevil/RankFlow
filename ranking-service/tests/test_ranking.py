import pytest
from ranking import Ranker

def test_rank_items_logic():
    ranker = Ranker()
    
    # Mock features
    # Item 1: High relevance, low popularity
    # Item 2: Low relevance, high popularity
    items_features = {
        "item1": {
            "relevance": 0.9,
            "popularity": 0.2,
            "freshness": 0.5,
            "user_affinity": 0.1
        },
        "item2": {
            "relevance": 0.2,
            "popularity": 0.9,
            "freshness": 0.5,
            "user_affinity": 0.1
        }
    }
    
    # Expected scores:
    # item1 = 0.4*0.9 + 0.3*0.2 + 0.2*0.5 + 0.1*0.1 = 0.36 + 0.06 + 0.10 + 0.01 = 0.53
    # item2 = 0.4*0.2 + 0.3*0.9 + 0.2*0.5 + 0.1*0.1 = 0.08 + 0.27 + 0.10 + 0.01 = 0.46
    
    results = ranker.rank_items(items_features)
    
    assert len(results) == 2
    assert results[0]['item_id'] == "item1"
    assert results[0]['rank'] == 1
    assert pytest.approx(results[0]['score']) == 0.53
    
    assert results[1]['item_id'] == "item2"
    assert results[1]['rank'] == 2
    assert pytest.approx(results[1]['score']) == 0.46

def test_rank_items_empty():
    ranker = Ranker()
    results = ranker.rank_items({})
    assert results == []

def test_rank_items_missing_features():
    ranker = Ranker()
    items_features = {
        "item1": {
            "relevance": 1.0
            # Missing other features, should default to 0
        }
    }
    # Score = 0.4*1.0 + 0 = 0.4
    results = ranker.rank_items(items_features)
    assert pytest.approx(results[0]['score']) == 0.4


def test_rank_items_assigns_sequential_ranks_for_tied_scores():
    ranker = Ranker()
    items_features = {
        "item1": {"relevance": 1.0},
        "item2": {"relevance": 1.0},
        "item3": {"relevance": 0.5}
    }

    results = ranker.rank_items(items_features)

    assert [item["rank"] for item in results] == [1, 2, 3]
    assert results[0]["score"] == results[1]["score"]
