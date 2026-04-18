import os
import sys
import json
import hashlib
import grpc
from concurrent import futures
import redis

# Add current directory to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Import generated gRPC code
# Note: These files must be generated using grpc_tools.protoc
import ranking_pb2
import ranking_pb2_grpc

from db import Database
from feature_store import FeatureStore
from ranking import Ranker
from cache import TTLCache
from observability import configure_logging, metrics, start_metrics_server, time_call

logger = configure_logging(__name__)

class RankingService(ranking_pb2_grpc.RankingServiceServicer):
    def __init__(self):
        self.feature_store = FeatureStore()
        self.ranker = Ranker()
        self.redis_client = redis.Redis(
            host=os.getenv("REDIS_HOST", "redis"),
            port=int(os.getenv("REDIS_PORT", 6379)),
            db=0,
            decode_responses=True
        )
        self.l1_cache = TTLCache(
            max_size=int(os.getenv("RANKING_L1_CACHE_SIZE", "5000")),
            ttl_seconds=int(os.getenv("RANKING_L1_CACHE_TTL_SECONDS", "15"))
        )

    def _cache_key(self, user_id, item_ids, algorithm):
        digest = hashlib.sha256(",".join(item_ids).encode("utf-8")).hexdigest()[:16]
        return f"ranking_cache:{user_id}:{algorithm}:{digest}"

    def _to_proto(self, ranked_results):
        return ranking_pb2.RankResponse(ranked_items=[
            ranking_pb2.RankedItem(
                item_id=item["item_id"],
                score=item["score"],
                rank=item["rank"]
            )
            for item in ranked_results
        ])

    def Rank(self, request, context):
        user_id = request.user_id
        item_ids = list(dict.fromkeys(request.item_ids))
        algorithm = request.algorithm
        invocation_metadata = context.invocation_metadata() if hasattr(context, "invocation_metadata") else []
        metadata = {key: value for key, value in invocation_metadata}
        request_id = metadata.get("x-request-id")
        trace_id = metadata.get("x-trace-id", request_id)
        cache_key = self._cache_key(user_id, item_ids, algorithm)
        record_timing = time_call("ranking_request_duration_ms", {"algorithm": algorithm})

        try:
            logger.info(f"Received Rank request for user {user_id} with {len(item_ids)} items", extra={
                "extra_fields": {
                    "event": "rank_request_received",
                    "user_id": user_id,
                    "item_count": len(item_ids),
                    "algorithm": algorithm,
                    "request_id": request_id,
                    "trace_id": trace_id
                }
            })

            l1_cached = self.l1_cache.get(cache_key)
            if l1_cached:
                metrics.increment("ranking_cache_total", {"layer": "l1", "result": "hit"})
                return self._to_proto(l1_cached)

            metrics.increment("ranking_cache_total", {"layer": "l1", "result": "miss"})

            cached_ranking = self.redis_client.get(cache_key)
            if cached_ranking:
                metrics.increment("ranking_cache_total", {"layer": "redis", "result": "hit"})
                cached_data = json.loads(cached_ranking)
                self.l1_cache.set(cache_key, cached_data)
                return self._to_proto(cached_data)
            metrics.increment("ranking_cache_total", {"layer": "redis", "result": "miss"})

            features = self.feature_store.get_features(user_id, item_ids)
            ranked_results = self.ranker.rank_items(features, algorithm)
        except Exception as e:
            logger.error(f"Error ranking items: {e}", extra={
                "extra_fields": {
                    "event": "rank_request_failed",
                    "user_id": user_id,
                    "request_id": request_id,
                    "trace_id": trace_id
                }
            })
            stale_ranking = self.redis_client.get(f"ranking_cache_stale:{user_id}")
            if stale_ranking:
                metrics.increment("ranking_fallback_total", {"type": "stale_cache"})
                return self._to_proto(json.loads(stale_ranking))

            metrics.increment("ranking_errors_total", {"type": "ranking"})
            context.abort(grpc.StatusCode.INTERNAL, "Internal error ranking items")
            return
        finally:
            record_timing()

        # Cache Results (Top N)
        top_n = ranked_results[:100] # Cache top 100
        try:
            self.l1_cache.set(cache_key, top_n)
            self.redis_client.setex(
                cache_key,
                60, # 1 minute TTL
                json.dumps(top_n)
            )
            self.redis_client.setex(
                f"ranking_cache_stale:{user_id}",
                300,
                json.dumps(top_n)
            )
        except Exception as e:
            logger.warning(f"Failed to cache ranking: {e}", extra={
                "extra_fields": {
                    "event": "ranking_cache_write_failed",
                    "user_id": user_id
                }
            })

        return self._to_proto(ranked_results)

def serve():
    # Initialize DB connection pool
    try:
        Database.initialize()
    except Exception as e:
        logger.critical("Failed to connect to DB, exiting.")
        sys.exit(1)

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    ranking_pb2_grpc.add_RankingServiceServicer_to_server(RankingService(), server)
    metrics_server = start_metrics_server(int(os.getenv("METRICS_PORT", "8000")))
    
    port = os.getenv("GRPC_PORT", "50051")
    server.add_insecure_port(f'[::]:{port}')
    logger.info(f"Ranking Service started on port {port}", extra={
        "extra_fields": {
            "event": "ranking_service_started",
            "grpc_port": port,
            "metrics_port": int(os.getenv("METRICS_PORT", "8000"))
        }
    })
    
    server.start()
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        server.stop(0)
        metrics_server.shutdown()
        Database.close_all()

if __name__ == '__main__':
    serve()
