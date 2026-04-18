# Ingestion Service (RankFlow)

A production-style, async ingestion pipeline that simulates Kafka/Flink-style consumers feeding ranking signals into Postgres and Redis while keeping the ranking service strictly read-only.

## Why async & read-only
- **Async ingestion** decouples write-heavy event flow from read-heavy ranking. Producers push events; consumers batch and commit to storage without blocking the ranker.
- **Read-only ranking service** preserves low-latency SLA. It only reads features; all writes happen in ingestion. This mirrors real recsys architectures where online ranking is separated from data pipelines.
- **Kafka/Flink analogy**: the generator simulates producers, the ingestion loop simulates consumers with batching, retries, and cache writes. Swapping the generator for a real Kafka consumer is straightforward.

## Data responsibilities
- **PostgreSQL** (source of truth)
  - Append to `user_item_history` (idempotent via `event_id` uniqueness).
  - Increment `items.popularity_score` (per interaction weight).
  - Upsert `user_item_affinity` aggregates.
- **Redis** (hot features)
  - Update `features:{user_id}:{item_id}` JSON with popularity/affinity deltas.
  - TTL 5–15 minutes; write-through invalidation on updates.

## Files
- `ingest.py` — main async pipeline: batches events, retries with exponential backoff, writes to Postgres/Redis, updates caches.
- `event_generator.py` — realistic traffic generator with configurable QPS, randomized users/items, weighted interaction types.
- `db.py` — asyncpg pool management.
- `redis_client.py` — shared Redis client (async).
- `models.py` — pydantic model for `InteractionEvent`.
- `requirements.txt` — dependencies.

## Running locally
```bash
# From repo root
export POSTGRES_HOST=postgres
export POSTGRES_USER=postgres
export POSTGRES_PASSWORD=postgres
export POSTGRES_DB=rankflow
export REDIS_HOST=redis

# Optional tuning
export GENERATOR_QPS=20
export BATCH_SIZE=50
export FLUSH_INTERVAL=2.0
export MAX_RETRIES=5

cd ingestion-service
pip install -r requirements.txt
python ingest.py
```

## Docker Compose
`docker-compose.yml` includes `ingestion-service`, sharing Postgres/Redis with the rest of RankFlow. Startup command: `python ingest.py`.

## Interview talking points
- **Decoupling & SLAs**: write path (ingestion) is async/batched; read path (ranking) stays fast and isolated.
- **Idempotency**: `event_id` uniqueness prevents double-writes; retries are safe.
- **Backpressure & batching**: queue + batch size + flush interval manage bursty traffic; mirrors Kafka consumer group behavior.
- **Cache-aside + invalidation**: Redis feature keys refreshed with TTL; writes setex after DB commit.
- **Data quality**: per-interaction weights, affinity aggregates, and popularity increments are applied consistently across DB and cache.
- **Extensibility**: swap generator with Kafka consumer; add DLQ; add schemas (Avro/Protobuf) for contract safety.

## Simulation realism
- Interaction mix: views > clicks > likes with tunable weights.
- Users/items chosen from configurable pools; QPS adjustable.
- Timestamps are UTC ISO-8601 for easy replay/ordering.
