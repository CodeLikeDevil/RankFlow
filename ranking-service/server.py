import os
import sys
import time
import json
import logging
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

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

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

    def Rank(self, request, context):
        user_id = request.user_id
        item_ids = request.item_ids
        algorithm = request.algorithm

        logger.info(f"Received Rank request for user {user_id} with {len(item_ids)} items")

        # 1. Check Ranking Cache
        cache_key = f"ranking_cache:{user_id}"
        cached_ranking = self.redis_client.get(cache_key)
        
        if cached_ranking:
            logger.info("Returning cached ranking")
            cached_data = json.loads(cached_ranking)
            # Filter/Verify cached items match requested items if necessary
            # For simplicity, we return cached if it exists, assuming request is for "top feed"
            # In a real scenario, we might need to intersect with requested item_ids
            
            response_items = []
            for item in cached_data:
                response_items.append(ranking_pb2.RankedItem(
                    item_id=item['item_id'],
                    score=item['score'],
                    rank=item['rank']
                ))
            return ranking_pb2.RankResponse(ranked_items=response_items)

        # 2. Fetch Features
        try:
            features = self.feature_store.get_features(user_id, item_ids)
        except Exception as e:
            logger.error(f"Error fetching features: {e}")
            context.abort(grpc.StatusCode.INTERNAL, "Internal error fetching features")
            return

        # 3. Rank Items
        try:
            ranked_results = self.ranker.rank_items(features, algorithm)
        except Exception as e:
            logger.error(f"Error ranking items: {e}")
            context.abort(grpc.StatusCode.INTERNAL, "Internal error ranking items")
            return

        # 4. Cache Results (Top N)
        top_n = ranked_results[:100] # Cache top 100
        try:
            self.redis_client.setex(
                cache_key,
                60, # 1 minute TTL
                json.dumps(top_n)
            )
        except Exception as e:
            logger.warning(f"Failed to cache ranking: {e}")

        # 5. Construct Response
        response_items = []
        for item in ranked_results:
            response_items.append(ranking_pb2.RankedItem(
                item_id=item['item_id'],
                score=item['score'],
                rank=item['rank']
            ))

        return ranking_pb2.RankResponse(ranked_items=response_items)

def serve():
    # Initialize DB connection pool
    try:
        Database.initialize()
    except Exception as e:
        logger.critical("Failed to connect to DB, exiting.")
        sys.exit(1)

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    ranking_pb2_grpc.add_RankingServiceServicer_to_server(RankingService(), server)
    
    port = os.getenv("GRPC_PORT", "50051")
    server.add_insecure_port(f'[::]:{port}')
    logger.info(f"Ranking Service started on port {port}")
    
    server.start()
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        server.stop(0)
        Database.close_all()

if __name__ == '__main__':
    serve()
