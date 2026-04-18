# RankFlow

RankFlow is a small distributed ranking system built to show how a personalized feed can be served through a simple microservice split:

- the API gateway handles HTTP, authentication, and request shaping
- the ranking service computes ordered results over candidate items
- the ingestion service consumes interaction events and keeps feature data warm
- PostgreSQL remains the source of truth
- Redis is used as the hot cache layer

The project is intentionally compact, but the service boundaries are the same ones you would keep in a larger recommendation or feed system.

## Purpose

This repository is meant to be useful for three things:

1. Learning how a ranking stack is composed end to end.
2. Demonstrating backend design trade-offs such as cache-aside reads, async writes, retries, and graceful degradation.
3. Serving as a practical coding project that can be run locally with Docker Compose.

## System Architecture

```text
Client
  |
  v
API Gateway (Node.js / Express / TypeScript)
  |
  +--> PostgreSQL for catalog reads
  |
  v
Ranking Service (Python / gRPC)
  |
  +--> L1 in-memory cache
  +--> Redis feature and ranking cache
  +--> PostgreSQL feature fallback

Interaction Events
  |
  v
Ingestion Service (Python / asyncio)
  |
  +--> PostgreSQL writes
  +--> Redis cache refresh
```

## Repository Layout

```text
api-gateway/       HTTP entry point, auth, rate limiting, request-level resilience
ranking-service/   gRPC ranking engine, feature lookup, ranking cache
ingestion-service/ async write pipeline for user interaction events
proto/             shared gRPC contract between gateway and ranking service
scripts/           local data seeding helpers
init.sql           schema and seed bootstrap for PostgreSQL
docker-compose.yml local development stack
```

## How the Flow Works

### Read path

1. A client authenticates through the API gateway and receives a JWT.
2. The client calls `/feed` or `/rank`.
3. The gateway fetches candidate items when needed and forwards a gRPC request to the ranking service.
4. The ranking service checks its local cache, then Redis, then falls back to PostgreSQL-backed feature lookup.
5. Ranked items are returned to the gateway and then to the client.

### Write path

1. The ingestion service generates or consumes interaction events.
2. Events are batched and written to PostgreSQL.
3. Aggregate scores such as popularity and affinity are updated.
4. Redis feature keys are refreshed so later ranking requests can stay on the fast path.

## Services

### API Gateway

The API gateway is the public edge of the system.

Responsibilities:

- expose HTTP endpoints
- issue and validate JWTs
- enforce request limits
- add request and trace identifiers
- call the ranking service over gRPC
- apply retries, circuit-breaker behavior, and stale fallback

See [api-gateway/README.md](/Users/malz/Documents/vijay%20projects/rank-flow/api-gateway/README.md).

### Ranking Service

The ranking service is the decision engine.

Responsibilities:

- receive ranking requests over gRPC
- resolve features from local cache, Redis, or PostgreSQL
- compute scores and return ordered results
- expose ranking metrics
- preserve stale results for graceful degradation

See [ranking-service/README.md](/Users/malz/Documents/vijay%20projects/rank-flow/ranking-service/README.md).

### Ingestion Service

The ingestion service owns the write-heavy path.

Responsibilities:

- generate or consume interaction events
- batch writes for efficiency
- update aggregates in PostgreSQL
- refresh feature cache entries in Redis

See [ingestion-service/README.md](/Users/malz/Documents/vijay%20projects/rank-flow/ingestion-service/README.md).

### Protobuf Contract

The `proto/` directory contains the shared gRPC schema that defines the request and response contract used by the gateway and ranking service.

See [proto/README.md](/Users/malz/Documents/vijay%20projects/rank-flow/proto/README.md).

## Local Setup

### Prerequisites

- Docker
- Docker Compose
- Node.js 18+ if you want to run the gateway outside Docker
- Python 3.11+ if you want to run the Python services outside Docker

### Start the full stack

```bash
docker-compose up --build
```

Services:

- API Gateway: `http://localhost:3000`
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`
- Ranking gRPC: `localhost:50051` inside the compose network

### Seed sample data

```bash
cd scripts
pip install -r requirements.txt
python seed_data.py
```

### Example usage

Get a token:

```bash
curl -X POST http://localhost:3000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"user_id":"user_1","password":"demo123"}'
```

Fetch a feed:

```bash
curl "http://localhost:3000/feed?limit=10" \
  -H "Authorization: Bearer <TOKEN>"
```

Rank a specific set of items:

```bash
curl -X POST http://localhost:3000/rank \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"item_ids":["item_1","item_2","item_3"],"algorithm":"default"}'
```

Inspect metrics:

```bash
curl http://localhost:3000/metrics
```

## Design Notes

### Why the ranking service is read-focused

The ranking service is optimized for low-latency reads. It should spend its time resolving features and scoring items, not processing write-heavy event traffic. That is why interaction processing lives in the ingestion service.

### Why there are multiple cache layers

- L1 memory cache avoids repeated network calls within a single ranking-service instance.
- Redis keeps hot features and recent rankings available across instances.
- PostgreSQL remains the durable source of truth.

This keeps the common path fast without making cache state authoritative.

### Why the gateway owns resilience

The API gateway is the right place for request-level protection because it can:

- enforce timeouts
- retry transient failures
- open a circuit when the ranking service is unhealthy
- return a degraded but valid response when upstream services fail

## Testing

### API gateway

```bash
cd api-gateway
npm install
npm test
```

Current tests focus on:

- request validation
- controller behavior
- ranking-service integration boundaries through mocks

### Ranking service

```bash
cd ranking-service
pip install -r requirements.txt
pytest tests/
```

Current tests focus on:

- cache hit and miss behavior
- ranking score calculation
- gRPC service responses

### Suggested next tests

- feed fallback when the ranking service is unavailable
- rate limit behavior under repeated requests
- stale cache behavior after Redis or DB failures
- ingestion batch retry and idempotency checks

## Development Notes

- The gateway and ranking service already include basic observability hooks.
- The ingestion service is written as an async pipeline so it can later be replaced with a real Kafka consumer without changing the rest of the architecture.
- The protobuf contract is intentionally small so both services can evolve without a large compatibility surface.

## Known Limitations

- Authentication is still demo-grade and uses a static password.
- Distributed tracing is only partially prepared through request and trace IDs; a full OpenTelemetry setup is still a next step.
- The ingestion service currently simulates producer behavior rather than consuming from Kafka.
- Docker Compose is the main local runtime; Kubernetes manifests are not part of this repository yet.
