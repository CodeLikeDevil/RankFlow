# Ingestion Service

The ingestion service owns the asynchronous write path in RankFlow. It processes user interaction events, persists them to PostgreSQL in batches, and refreshes the Redis feature cache so ranking requests can stay on a read-optimized path.

## Purpose

This service exists so the ranking service does not need to handle write-heavy workloads directly.

Responsibilities:

- generate or consume interaction events
- batch and retry writes
- update popularity and affinity aggregates
- refresh Redis feature keys after successful writes

This is the same split you would keep in a larger recommendation system: writes are asynchronous, reads are latency-sensitive.

## Architecture

```text
event_generator.py
  |
  v
async queue
  |
  v
ingest.py
  |
  +--> PostgreSQL batch writes
  +--> Redis cache refresh
```

## Main Components

### `ingest.py`

The main pipeline.

Responsibilities:

- pull events from the queue
- batch by size and flush interval
- retry failed batches with exponential backoff
- write durable state first
- refresh cached feature values after the database transaction succeeds

### `event_generator.py`

A local event source used for simulation and development.

It creates weighted interaction traffic for:

- `view`
- `click`
- `like`

### `models.py`

Defines the `InteractionEvent` model used by the pipeline.

### `db.py`

Owns the async PostgreSQL pool for this service.

### `redis_client.py`

Shared Redis client access.

## Data Ownership

### PostgreSQL

The ingestion service writes to:

- `user_item_history` for raw interactions
- `items.popularity_score` for item-level aggregates
- `user_item_affinity` for user-item aggregates

### Redis

The ingestion service updates:

- `features:{user_id}:{item_id}`

Those keys are kept warm so the ranking service can reuse them without going back to PostgreSQL on every request.

## How to Run

### With Docker Compose

From the repository root:

```bash
docker-compose up --build
```

### Standalone

```bash
cd ingestion-service
pip install -r requirements.txt
python ingest.py
```

Common environment variables:

- `POSTGRES_HOST`
- `POSTGRES_PORT`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `REDIS_HOST`
- `REDIS_PORT`
- `GENERATOR_QPS`
- `BATCH_SIZE`
- `FLUSH_INTERVAL`
- `MAX_RETRIES`

## Design Choices

### Why batching is important here

Interaction traffic is usually high volume and bursty. Batching keeps the write path more efficient and reduces the overhead of many small database operations.

### Why retries are here instead of in the ranking service

Retries on the write path can usually be tolerated as long as idempotency is preserved. Retries on the ranking path are much more sensitive to latency. That is why the retry budget here is more generous.

### Why Redis is updated after the database commit

PostgreSQL is the durable store. Updating Redis after the transaction commits avoids caching state that never became durable.

## Testing Ideas

The repository does not yet include a dedicated ingestion-service test suite, but these are the most useful next tests:

- batch retry behavior
- idempotent handling of duplicate event ids
- Redis refresh after successful DB commit
- no cache write when the DB transaction fails
