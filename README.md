# RankFlow: Distributed Real-Time Ranking Microservice

RankFlow is a production-grade, distributed ranking system designed to handle high-throughput real-time ranking requests. It demonstrates a microservices architecture using Node.js, Python, gRPC, PostgreSQL, and Redis.

## 🏗 Architecture

```ascii
+----------------+      +----------------+      +----------------+
|   Client App   | ---> |   API Gateway  | ---> | Ranking Service|
| (Web/Mobile)   |      | (Node.js/Exp)  |      |    (Python)    |
+----------------+      +-------+--------+      +--------+-------+
                                |                        |
                                v                        v
                        +----------------+      +----------------+
                        |   Redis Cache  |      |   PostgreSQL   |
                        | (Features/Top) |      | (Persistence)  |
                        +----------------+      +----------------+
```

### Components

1.  **API Gateway (Node.js + TypeScript)**
    -   Entry point for all client requests.
    -   Handles authentication (placeholder), validation, and routing.
    -   Communicates with the Ranking Service via **gRPC** for low-latency inter-service communication.
    -   Stateless and horizontally scalable.

2.  **Ranking Service (Python)**
    -   Core business logic for ranking items.
    -   Implements a weighted scoring algorithm:
        `score = 0.4*relevance + 0.3*popularity + 0.2*freshness + 0.1*user_affinity`
    -   **Feature Store**: Fetches features from Redis (hot) or PostgreSQL (cold).
    -   **Thread Pool**: Uses gRPC thread pool for concurrent request handling.
    -   **Caching**: Caches top-N rankings in Redis to reduce compute load.

3.  **PostgreSQL**
    -   Persistent storage for Users, Items, Interaction History, and Algorithm configurations.
    -   Source of truth for cold features.

4.  **Redis**
    -   **Feature Cache**: Stores frequently accessed item/user features (`features:{user}:{item}`).
    -   **Ranking Cache**: Stores computed top-N lists (`ranking_cache:{user}`).
    -   Reduces latency and database load.

## 🚀 Getting Started

### Prerequisites
-   Docker & Docker Compose

### Run the System
```bash
docker-compose up --build
```

### Test the API
**Endpoint:** `POST http://localhost:3000/rank`

**Body:**
```json
{
  "user_id": "u1",
  "item_ids": ["i1", "i2", "i3", "i4", "i5"],
  "algorithm": "default"
}
```

**Response:**
```json
{
  "ranked_items": [
    { "item_id": "i1", "score": 0.85, "rank": 1 },
    { "item_id": "i4", "score": 0.72, "rank": 2 },
    ...
  ]
}
```

## 🧪 Testing

This project includes comprehensive unit tests with mocking to ensure reliability and correctness.

### Running Python Tests (Ranking Service)
The Ranking Service uses `pytest` and `unittest.mock` to test scoring logic, feature fetching, and gRPC handlers without needing live DB/Redis connections.

```bash
# Install test dependencies
pip install -r ranking-service/requirements.txt

# Run tests
cd ranking-service
pytest tests/
```

### Running Node.js Tests (API Gateway)
The API Gateway uses `Jest` and `Supertest` to test the Express controller and mock the gRPC client.

```bash
# Install dependencies
cd api-gateway
npm install

# Run tests
npm test
```

## 📈 Scaling Strategies (Interview Talking Points)

1.  **Horizontal Scaling**:
    -   **API Gateway**: Stateless, can be scaled behind a Load Balancer (Nginx/AWS ALB).
    -   **Ranking Service**: Stateless compute. Can scale replicas based on CPU utilization.

2.  **Caching Strategy**:
    -   **Multi-Level Caching**: Local memory cache (L1) + Redis (L2).
    -   **Cache Invalidation**: TTL-based for features (5-15m) and rankings (1-5m). Event-driven invalidation (e.g., Kafka) for immediate updates when item data changes.

3.  **Database Scaling**:
    -   **Read Replicas**: Offload read-heavy feature fetching to replicas.
    -   **Sharding**: Shard `user_item_history` by `user_id` for massive scale.

4.  **Fault Tolerance**:
    -   **Circuit Breakers**: Implement in API Gateway to prevent cascading failures if Ranking Service is down.
    -   **Graceful Degradation**: If Redis is down, fall back to DB. If DB is slow, return fallback/random rankings or cached stale data.

5.  **Asynchronous Processing**:
    -   Use a message queue (Kafka/RabbitMQ) for writing `user_item_history` to avoid blocking the read path.

## 🛠 Tech Stack
-   **Language**: TypeScript (Node.js), Python 3.9
-   **Frameworks**: Express, gRPC
-   **Data**: PostgreSQL, Redis
-   **Infra**: Docker, Docker Compose

## 📂 Project Structure
```
rankflow/
├── api-gateway/       # Node.js Express App
├── ranking-service/   # Python gRPC Service
├── proto/             # Shared Protocol Buffers
├── docker-compose.yml # Orchestration
└── init.sql           # DB Schema & Seed
```
