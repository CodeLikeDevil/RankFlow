# API Gateway

The API gateway is the HTTP entry point for RankFlow. It translates client requests into the internal calls the rest of the system expects and keeps transport concerns out of the ranking service.

## Purpose

This service exists to do the work that belongs at the edge:

- accept HTTP requests from clients
- authenticate users
- expose the catalog and feed endpoints
- call the ranking service over gRPC
- apply request-level resilience and fallback behavior
- publish operational signals such as logs and metrics

The gateway is intentionally stateless so it can be scaled horizontally without coordination.

## Architecture

```text
Client
  |
  v
Express App
  |
  +--> auth middleware
  +--> request context middleware
  +--> structured logging
  +--> rate limiting
  |
  +--> items controller ------> PostgreSQL
  +--> feed controller -------+
  +--> rank controller -------+--> ranking.service.ts --> gRPC client --> ranking-service
```

## Main Components

### `src/index.ts`

Application bootstrap. It wires middleware, routes, health checks, and metrics exposure.

### `src/auth.ts`

Authentication boundary for the HTTP layer.

Responsibilities:

- issue JWTs
- validate bearer tokens
- attach `userId` to the request object

### `src/items.controller.ts`

Catalog read endpoints.

Responsibilities:

- fetch items from PostgreSQL
- support filtering, sorting, and pagination
- return a stable public response shape for the catalog APIs

### `src/feed.controller.ts`

Personalized feed endpoint.

Responsibilities:

- resolve the current user from auth
- fetch candidate item ids from PostgreSQL
- request ranking from the ranking service
- return paginated ranked results

### `src/rank.controller.ts`

Direct ranking endpoint for a user-provided list of item ids.

### `src/ranking.service.ts`

Gateway-side orchestration for the ranking-service call.

Responsibilities:

- add gRPC metadata such as request id and trace id
- enforce timeouts
- retry transient failures with backoff
- open a simple circuit breaker after repeated failures
- return stale cached results or a safe default ordering when needed

### `src/observability.ts`

Small request-scoped observability helpers.

Responsibilities:

- create request ids and trace ids
- emit JSON logs
- expose lightweight Prometheus-style metrics

### `src/rate-limit.ts`

Redis-backed rate limiting with a local in-process fallback.

## Public API

### `POST /auth/login`

Returns a JWT for a user id and password.

Example:

```bash
curl -X POST http://localhost:3000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"user_id":"user_1","password":"demo123"}'
```

### `GET /items`

List catalog items.

Query parameters:

- `category`
- `limit`
- `offset`
- `sort`
- `order`

### `GET /items/:id`

Fetch a single item.

### `GET /categories`

List available categories.

### `GET /feed`

Return a ranked feed for the authenticated user.

Headers:

- `Authorization: Bearer <token>`

### `POST /rank`

Return a ranked list for a supplied set of items.

Headers:

- `Authorization: Bearer <token>`

Body:

```json
{
  "item_ids": ["item_1", "item_2"],
  "algorithm": "default"
}
```

### `GET /health`

Simple liveness check.

### `GET /metrics`

Text metrics endpoint intended for local inspection or scraping.

## How to Run

### With Docker Compose

Run from the repository root:

```bash
docker-compose up --build
```

### Standalone

```bash
cd api-gateway
npm install
npm run dev
```

Environment variables commonly used:

- `PORT`
- `GRPC_HOST`
- `GRPC_PORT`
- `PROTO_PATH`
- `POSTGRES_HOST`
- `POSTGRES_PORT`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `JWT_SECRET`
- `JWT_ISSUER`
- `JWT_AUDIENCE`
- `REDIS_URL`

## Design Choices

### Why the gateway talks to PostgreSQL for catalog reads

Catalog endpoints are simple lookup endpoints and do not need to pass through the ranking service. Keeping them local to the gateway avoids unnecessary hops.

### Why the gateway owns fallback behavior

The client should still get a valid response if ranking is temporarily unavailable. The gateway is the best place to make that decision because it understands HTTP contracts and can degrade the response shape safely.

### Why rate limiting sits here

Rate limiting is part of protecting the public interface, not ranking logic. Putting it in the gateway keeps abuse controls close to the entry point.

## Testing

```bash
cd api-gateway
npm install
npm test
```

The current test suite covers:

- successful ranking requests
- invalid request handling
- controller behavior when the ranking layer fails
