import os
import json
import redis
from db import Database
from datetime import datetime
from cache import TTLCache
from observability import configure_logging, metrics, time_call

logger = configure_logging(__name__)

class FeatureStore:
    def __init__(self):
        self.redis_client = redis.Redis(
            host=os.getenv("REDIS_HOST", "redis"),
            port=int(os.getenv("REDIS_PORT", 6379)),
            db=0,
            decode_responses=True
        )
        self.l1_cache = TTLCache(
            max_size=int(os.getenv("FEATURE_L1_CACHE_SIZE", "50000")),
            ttl_seconds=int(os.getenv("FEATURE_L1_CACHE_TTL_SECONDS", "30"))
        )

    def get_features(self, user_id, item_ids):
        """
        Fetch features for a list of items for a given user.
        Returns a dictionary mapping item_id to feature dict.
        """
        record_timing = time_call("feature_lookup_duration_ms", {"source": "mixed"})
        features = {}
        missing_items = []
        deduped_item_ids = list(dict.fromkeys(item_ids))

        # 1. Try fetching from L1 cache before Redis.
        for item_id in deduped_item_ids:
            l1_value = self.l1_cache.get(f"{user_id}:{item_id}")
            if l1_value:
                features[item_id] = l1_value
                metrics.increment("feature_cache_total", {"layer": "l1", "result": "hit"})
            else:
                missing_items.append(item_id)
                metrics.increment("feature_cache_total", {"layer": "l1", "result": "miss"})

        # 2. Fetch remaining values from Redis
        pipeline = self.redis_client.pipeline()
        for item_id in missing_items:
            pipeline.get(f"features:{user_id}:{item_id}")

        results = pipeline.execute()

        missing_from_redis = []
        for item_id, result in zip(missing_items, results):
            if result:
                parsed = json.loads(result)
                features[item_id] = parsed
                self.l1_cache.set(f"{user_id}:{item_id}", parsed)
                metrics.increment("feature_cache_total", {"layer": "redis", "result": "hit"})
            else:
                missing_from_redis.append(item_id)
                metrics.increment("feature_cache_total", {"layer": "redis", "result": "miss"})

        # 3. Fetch missing features from PostgreSQL
        if missing_from_redis:
            db_features = self._fetch_from_db(user_id, missing_from_redis)
            features.update(db_features)

            # Cache the fetched features
            if db_features:
                pipeline = self.redis_client.pipeline()
                for item_id, feat in db_features.items():
                    self.l1_cache.set(f"{user_id}:{item_id}", feat)
                    pipeline.setex(
                        f"features:{user_id}:{item_id}",
                        300, # 5 minutes TTL
                        json.dumps(feat)
                    )
                pipeline.execute()
                metrics.increment("feature_cache_total", {"layer": "db", "result": "hit"}, len(db_features))

        record_timing()

        return features

    def _fetch_from_db(self, user_id, item_ids):
        """
        Fetch features from PostgreSQL for missing items.
        Calculates popularity, freshness, and affinity.
        """
        conn = Database.get_connection()
        cursor = conn.cursor()
        fetched_features = {}
        record_timing = time_call("feature_db_duration_ms", {"query": "item_features"})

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
            logger.error(f"Error fetching from DB: {e}", extra={
                "extra_fields": {
                    "event": "feature_db_error",
                    "user_id": user_id,
                    "item_count": len(item_ids)
                }
            })
        finally:
            record_timing()
            cursor.close()
            Database.return_connection(conn)

        return fetched_features
