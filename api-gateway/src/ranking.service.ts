import * as grpc from '@grpc/grpc-js';
import { performance } from 'perf_hooks';
import { client } from './grpc.client';
import { logEvent, recordGatewayCache, recordGatewayError, recordGrpcCall } from './observability';
import { createClient, RedisClientType } from 'redis';

type RankRequest = {
    user_id: string;
    item_ids: string[];
    algorithm: string;
    trace_id?: string;
    request_id?: string;
};

type RankedItem = {
    item_id: string;
    score: number;
    rank: number;
};

type RankResponse = {
    ranked_items: RankedItem[];
    degraded?: boolean;
    source?: string;
};

class CircuitBreaker {
    private failures = 0;
    private openedAt = 0;

    constructor(
        private readonly threshold: number,
        private readonly cooldownMs: number
    ) {}

    canRequest(): boolean {
        if (this.failures < this.threshold) {
            return true;
        }

        if (Date.now() - this.openedAt >= this.cooldownMs) {
            this.failures = 0;
            return true;
        }

        return false;
    }

    onSuccess(): void {
        this.failures = 0;
        this.openedAt = 0;
    }

    onFailure(): void {
        this.failures += 1;
        if (this.failures >= this.threshold && this.openedAt === 0) {
            this.openedAt = Date.now();
        }
    }
}

const breaker = new CircuitBreaker(
    parseInt(process.env.CIRCUIT_BREAKER_THRESHOLD || '5', 10),
    parseInt(process.env.CIRCUIT_BREAKER_COOLDOWN_MS || '5000', 10)
);

let redisClientPromise: Promise<RedisClientType | null> | null = null;

async function getRedisClient(): Promise<RedisClientType | null> {
    if (redisClientPromise) {
        return redisClientPromise;
    }

    const redisUrl = process.env.REDIS_URL;
    if (!redisUrl) {
        redisClientPromise = Promise.resolve(null);
        return redisClientPromise;
    }

    const redis = createClient({ url: redisUrl });
    redisClientPromise = redis.connect()
        .then(() => redis)
        .catch(() => null);

    return redisClientPromise;
}

function delay(ms: number): Promise<void> {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function defaultRanking(itemIds: string[]): RankResponse {
    return {
        ranked_items: itemIds.map((itemId, index) => ({
            item_id: itemId,
            score: 0,
            rank: index + 1
        })),
        degraded: true,
        source: 'default'
    };
}

async function readStaleCache(userId: string): Promise<RankResponse | null> {
    const redis = await getRedisClient();
    if (!redis) {
        recordGatewayCache('feed_stale', 'miss');
        return null;
    }

    const cached = await redis.get(`feed:stale:${userId}`);
    if (!cached) {
        recordGatewayCache('feed_stale', 'miss');
        return null;
    }

    recordGatewayCache('feed_stale', 'hit');
    return {
        ranked_items: JSON.parse(cached),
        degraded: true,
        source: 'stale_cache'
    };
}

export async function writeStaleCache(userId: string, rankedItems: RankedItem[]): Promise<void> {
    const redis = await getRedisClient();
    if (!redis) {
        return;
    }

    await redis.setEx(`feed:stale:${userId}`, 300, JSON.stringify(rankedItems));
    recordGatewayCache('feed_stale', 'write');
}

function executeGrpc(request: RankRequest): Promise<RankResponse> {
    const metadata = new grpc.Metadata();
    if (request.request_id) {
        metadata.set('x-request-id', request.request_id);
    }
    if (request.trace_id) {
        metadata.set('x-trace-id', request.trace_id);
    }

    return new Promise((resolve, reject) => {
        client.Rank(
            {
                user_id: request.user_id,
                item_ids: request.item_ids,
                algorithm: request.algorithm
            },
            metadata,
            { deadline: Date.now() + parseInt(process.env.GRPC_TIMEOUT_MS || '150', 10) },
            (err: grpc.ServiceError | null, response: RankResponse) => {
                if (err) {
                    reject(err);
                    return;
                }
                resolve(response);
            }
        );
    });
}

export async function rankWithResilience(request: RankRequest): Promise<RankResponse> {
    const retries = parseInt(process.env.GRPC_RETRIES || '2', 10);
    const baseDelayMs = parseInt(process.env.GRPC_RETRY_BASE_MS || '25', 10);

    if (!breaker.canRequest()) {
        const fallback = await readStaleCache(request.user_id);
        recordGrpcCall(0, 'fallback');
        return fallback || defaultRanking(request.item_ids);
    }

    for (let attempt = 0; attempt <= retries; attempt += 1) {
        const startedAt = performance.now();
        try {
            const response = await executeGrpc(request);
            breaker.onSuccess();
            recordGrpcCall(Number((performance.now() - startedAt).toFixed(2)), 'ok');
            return response;
        } catch (error) {
            breaker.onFailure();
            recordGatewayError('grpc_rank_failure');
            logEvent('grpc_rank_retry', {
                request_id: request.request_id,
                trace_id: request.trace_id,
                user_id: request.user_id,
                attempt
            });

            if (attempt === retries) {
                break;
            }

            const delayMs = baseDelayMs * Math.pow(2, attempt) + Math.floor(Math.random() * 20);
            await delay(delayMs);
        }
    }

    const fallback = await readStaleCache(request.user_id);
    recordGrpcCall(0, 'fallback');
    return fallback || defaultRanking(request.item_ids);
}
