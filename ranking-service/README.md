# Ranking Service

The ranking service is the internal scoring engine for RankFlow. It accepts a user id and a list of candidate items, resolves the required features, computes scores, and returns the ordered result over gRPC.

## Purpose

This service keeps ranking concerns separate from HTTP concerns and write-heavy ingestion concerns.

Responsibilities:

- expose a gRPC contract for ranking
- resolve item and user-item features
- maintain a fast read path through local and Redis cache
- fall back to PostgreSQL when cached features are missing
- keep a stale ranking available for degraded reads

## Architecture

```text
gRPC request
  |
  v
server.py
  |
  +--> local ranking cache
  +--> Redis ranking cache
  +--> FeatureStore
         |
         +--> local feature cache
         +--> Redis feature cache
         +--> PostgreSQL fallback
  |
  v
ranking.py
  |
  v
RankResponse
```

## Main Components

### `server.py`

The gRPC service entry point.

Responsibilities:

- receive `Rank` requests
- create stable cache keys
- return cached rankings when possible
- delegate feature lookup and scoring
- keep stale ranking data for fallback
- expose a metrics server

### `feature_store.py`

Feature resolution layer.

Responsibilities:

- deduplicate incoming item ids
- check the in-memory cache first
- batch Redis reads through a pipeline
- fetch missing features from PostgreSQL
- write resolved features back into cache

### `ranking.py`

Pure scoring logic.

The current implementation uses a weighted formula:

```text
score =
  0.4 * relevance +
  0.3 * popularity +
  0.2 * freshness +
  0.1 * user_affinity
```

### `db.py`

PostgreSQL connection pool management for the service.

### `cache.py`

Simple in-process TTL cache used as the L1 layer.

### `observability.py`

JSON logging and lightweight metrics support.

## gRPC Contract

The service implements `ranking.RankingService` from [proto/ranking.proto](/Users/malz/Documents/vijay%20projects/rank-flow/proto/ranking.proto).

Method:

- `Rank(RankRequest) returns (RankResponse)`

Request fields:

- `user_id`
- `item_ids`
- `algorithm`

Response fields:

- `ranked_items`

Each ranked item includes:

- `item_id`
- `score`
- `rank`

## How It Works

1. The service receives a `RankRequest`.
2. It builds a deterministic cache key from `user_id`, `algorithm`, and the candidate items.
3. It checks the in-memory ranking cache.
4. If needed, it checks Redis for a cached ranking.
5. On a miss, it asks the feature store for per-item features.
6. It computes scores and sorts items.
7. It writes the top results back to cache and returns the full response.

If ranking fails after a cacheable response has already been produced before, the service tries to serve that stale ranking instead of failing hard.

## How to Run

### With Docker Compose

From the repository root:

```bash
docker-compose up --build
```

### Standalone

```bash
cd ranking-service
pip install -r requirements.txt
python server.py
```

Common environment variables:

- `GRPC_PORT`
- `METRICS_PORT`
- `POSTGRES_HOST`
- `POSTGRES_PORT`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_POOL_MIN`
- `POSTGRES_POOL_MAX`
- `REDIS_HOST`
- `REDIS_PORT`
- `FEATURE_L1_CACHE_SIZE`
- `FEATURE_L1_CACHE_TTL_SECONDS`
- `RANKING_L1_CACHE_SIZE`
- `RANKING_L1_CACHE_TTL_SECONDS`

## Design Choices

### Why the ranking logic is separate from the feature store

The scoring function and the feature retrieval path change for different reasons. Keeping them separate makes it easier to tune the algorithm without rewriting storage logic.

### Why there is both local cache and Redis cache

Local cache helps repeated requests inside the same process. Redis helps share hot data across service instances. Both together reduce load on PostgreSQL while keeping PostgreSQL authoritative.

### Why the service is read-only

Ranking requests should remain fast and predictable. Moving interaction writes out of this service keeps latency tighter and failure modes simpler.

## Testing

```bash
cd ranking-service
pip install -r requirements.txt
pytest tests/
```

Tests cover:

- ranking formula correctness
- feature store cache behavior
- ranking-service cache hit and miss paths
