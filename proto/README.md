# Protobuf Contract

The `proto/` directory holds the shared interface between the API gateway and the ranking service.

## Purpose

This contract exists to keep both services aligned on:

- request shape
- response shape
- service method names
- field semantics

Even in a small system, having the contract in one place avoids drift between the caller and the callee.

## Files

### `ranking.proto`

Defines the `RankingService` gRPC API used by RankFlow.

Service:

- `RankingService`

Method:

- `Rank`

Messages:

- `RankRequest`
- `RankedItem`
- `RankResponse`

## How to Use It

### From the API gateway

The gateway loads `ranking.proto` dynamically and creates a gRPC client from it.

### From the ranking service

The ranking service implements the generated `RankingServiceServicer`.

## Contract Design Notes

### Why the contract is intentionally small

The gateway only needs one ranking operation today. Keeping the protobuf surface small makes it easier to evolve the system without carrying unused methods or messages.

### Why `item_ids` are passed in directly

Candidate generation is currently owned by the gateway. The ranking service is focused on scoring and ordering, so the contract reflects that boundary.
