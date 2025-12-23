import os
import json
import redis
import logging
from db import Database
from datetime import datetime

logger = logging.getLogger(__name__)

class FeatureStore:
    def __init__(self):
        self.redis_client = redis.Redis(
            host=os.getenv("REDIS_HOST", "redis"),
            port=int(os.getenv("REDIS_PORT", 6379)),
            db=0,
            decode_responses=True
        )

    def get_features(self, user_id, item_ids):
        """
        Fetch features for a list of items for a given user.
        Returns a dictionary mapping item_id to feature dict.
        """
        features = {}
        missing_items = []

        # 1. Try fetching from Redis
        pipeline = self.redis_client.pipeline()
        for item_id in item_ids:
            pipeline.get(f"features:{user_id}:{item_id}")
        
        results = pipeline.execute()

        for item_id, result in zip(item_ids, results):
            if result:
                features[item_id] = json.loads(result)
            else:
                missing_items.append(item_id)

        # 2. Fetch missing features from PostgreSQL
        if missing_items:
            db_features = self._fetch_from_db(user_id, missing_items)
            features.update(db_features)
            
            # Cache the fetched features
            if db_features:
                pipeline = self.redis_client.pipeline()
                for item_id, feat in db_features.items():
                    pipeline.setex(
                        f"features:{user_id}:{item_id}",
                        300, # 5 minutes TTL
                        json.dumps(feat)
                    )
                pipeline.execute()

        return features

    def _fetch_from_db(self, user_id, item_ids):
        """
        Fetch features from PostgreSQL for missing items.
        Calculates popularity, freshness, and affinity.
        """
        conn = Database.get_connection()
        cursor = conn.cursor()
        fetched_features = {}

        try:
            # Fetch item details (popularity, created_at)
            # We use ANY(%s) for array parameter
            cursor.execute(
                "SELECT item_id, popularity_score, created_at FROM items WHERE item_id = ANY(%s)",
                (item_ids,)
            )
            item_rows = cursor.fetchall()
            
            # Fetch user interactions for affinity
            cursor.execute(
                """
                SELECT item_id, COUNT(*) 
                FROM user_item_history 
                WHERE user_id = %s AND item_id = ANY(%s)
                GROUP BY item_id
                """,
                (user_id, item_ids)
            )
            interaction_rows = {row[0]: row[1] for row in cursor.fetchall()}

            now = datetime.now()

            for row in item_rows:
                item_id = row[0]
                popularity = row[1]
                created_at = row[2]
                
                # Calculate freshness (simple decay or normalized age)
                # For simplicity: 1.0 if new, decays over time
                days_old = (now - created_at).days if created_at else 0
                freshness = max(0, 1.0 - (days_old / 30.0)) # 0 after 30 days

                # Affinity: normalized interaction count (capped at 1.0)
                interaction_count = interaction_rows.get(item_id, 0)
                affinity = min(1.0, interaction_count * 0.2)

                # Relevance: Mocked or derived. Let's use a random value or 0.5 as baseline
                relevance = 0.5 

                fetched_features[item_id] = {
                    "popularity": float(popularity) if popularity else 0.0,
                    "freshness": float(freshness),
                    "user_affinity": float(affinity),
                    "relevance": relevance
                }

        except Exception as e:
            logger.error(f"Error fetching from DB: {e}")
        finally:
            cursor.close()
            Database.return_connection(conn)

        return fetched_features
