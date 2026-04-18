import { NextFunction, Request, Response } from 'express';
import { createClient, RedisClientType } from 'redis';
import { recordGatewayError } from './observability';

const WINDOW_SECONDS = parseInt(process.env.RATE_LIMIT_WINDOW_SECONDS || '60', 10);
const MAX_REQUESTS = parseInt(process.env.RATE_LIMIT_MAX_REQUESTS || '120', 10);

const localRateState = new Map<string, { count: number; expiresAt: number }>();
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

    const client = createClient({ url: redisUrl });
    client.on('error', () => {
        recordGatewayError('rate_limit_redis');
    });

    redisClientPromise = client.connect()
        .then(() => client)
        .catch(() => null);

    return redisClientPromise;
}

function applyLocalLimit(key: string): { allowed: boolean; remaining: number } {
    const now = Date.now();
    const existing = localRateState.get(key);

    if (!existing || existing.expiresAt <= now) {
        localRateState.set(key, { count: 1, expiresAt: now + WINDOW_SECONDS * 1000 });
        return { allowed: true, remaining: MAX_REQUESTS - 1 };
    }

    existing.count += 1;
    return { allowed: existing.count <= MAX_REQUESTS, remaining: Math.max(0, MAX_REQUESTS - existing.count) };
}

export async function redisRateLimit(req: Request, res: Response, next: NextFunction): Promise<void> {
    const identifier = String((req as Request & { user?: { userId?: string } }).user?.userId || req.ip || 'anonymous');
    const key = `rate_limit:${identifier}`;

    try {
        const redis = await getRedisClient();
        if (!redis) {
            const result = applyLocalLimit(key);
            res.setHeader('x-ratelimit-remaining', result.remaining);
            if (!result.allowed) {
                res.status(429).json({ error: 'Rate limit exceeded' });
                return;
            }
            next();
            return;
        }

        const count = await redis.incr(key);
        if (count === 1) {
            await redis.expire(key, WINDOW_SECONDS);
        }

        res.setHeader('x-ratelimit-remaining', Math.max(0, MAX_REQUESTS - count));
        if (count > MAX_REQUESTS) {
            res.status(429).json({ error: 'Rate limit exceeded' });
            return;
        }

        next();
    } catch (_error) {
        recordGatewayError('rate_limit_failure');
        const result = applyLocalLimit(key);
        if (!result.allowed) {
            res.status(429).json({ error: 'Rate limit exceeded' });
            return;
        }
        next();
    }
}
