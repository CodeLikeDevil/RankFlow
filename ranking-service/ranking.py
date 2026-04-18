class Ranker:
    def __init__(self):
        # Default weights
        self.weights = {
            "relevance": 0.4,
            "popularity": 0.3,
            "freshness": 0.2,
            "user_affinity": 0.1
        }

    def rank_items(self, items_features, algorithm="default"):
        """
        Rank items based on features and algorithm weights.
        items_features: dict {item_id: {feature_name: value}}
        """
        if not items_features:
            return []

        # In a real system, we might fetch weights from DB based on algorithm_id
        weights = self.weights # Placeholder for algorithm switching logic

        ranked_results = [
            {
                "item_id": item_id,
                "score": (
                    weights["relevance"] * features.get("relevance", 0) +
                    weights["popularity"] * features.get("popularity", 0) +
                    weights["freshness"] * features.get("freshness", 0) +
                    weights["user_affinity"] * features.get("user_affinity", 0)
                )
            }
            for item_id, features in items_features.items()
        ]

        # Sort descending by score
        ranked_results.sort(key=lambda item: item["score"], reverse=True)
        
        # Add rank index
        for i, item in enumerate(ranked_results):
            item["rank"] = i + 1
            
        return ranked_results
