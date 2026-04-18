jest.mock('pg', () => {
    const query = jest.fn();
    return {
        Pool: jest.fn().mockImplementation(() => ({
            query
        })),
        __query: query
    };
});

jest.mock('../src/ranking.service', () => ({
    rankWithResilience: jest.fn(),
    writeStaleCache: jest.fn()
}));

jest.mock('../src/observability', () => ({
    recordGatewayError: jest.fn()
}));

import express from 'express';
import request from 'supertest';
import { getFeed } from '../src/feed.controller';
import { rankWithResilience, writeStaleCache } from '../src/ranking.service';
import { recordGatewayError } from '../src/observability';

const pgModule = jest.requireMock('pg') as { __query: jest.Mock };
const poolQuery = pgModule.__query;

function buildApp(withUser = true) {
    const app = express();
    app.use((req: any, _res, next) => {
        if (withUser) {
            req.user = { userId: 'user_1' };
        }
        req.requestId = 'req-feed';
        req.traceId = 'trace-feed';
        next();
    });
    app.get('/feed', getFeed);
    return app;
}

describe('GET /feed', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('should return 401 when the user is missing', async () => {
        const res = await request(buildApp(false)).get('/feed');

        expect(res.status).toBe(401);
        expect(rankWithResilience).not.toHaveBeenCalled();
    });

    it('should return an empty feed when there are no candidate items', async () => {
        poolQuery.mockResolvedValue({ rows: [] });

        const res = await request(buildApp()).get('/feed');

        expect(res.status).toBe(200);
        expect(res.body).toEqual({ feed: [], total: 0, limit: 20, offset: 0 });
        expect(rankWithResilience).not.toHaveBeenCalled();
    });

    it('should rank candidates and apply pagination', async () => {
        poolQuery.mockResolvedValue({
            rows: [{ item_id: 'i1' }, { item_id: 'i2' }, { item_id: 'i3' }, { item_id: 'i4' }]
        });

        (rankWithResilience as jest.Mock).mockResolvedValue({
            ranked_items: [
                { item_id: 'i4', score: 0.9, rank: 1 },
                { item_id: 'i3', score: 0.8, rank: 2 },
                { item_id: 'i2', score: 0.7, rank: 3 },
                { item_id: 'i1', score: 0.6, rank: 4 }
            ],
            degraded: true,
            source: 'stale_cache'
        });

        const res = await request(buildApp()).get('/feed?limit=2&offset=1&category=sports');

        expect(res.status).toBe(200);
        expect(poolQuery).toHaveBeenCalledWith(
            expect.stringContaining('WHERE category = $1'),
            ['sports', 53]
        );
        expect(rankWithResilience).toHaveBeenCalledWith({
            user_id: 'user_1',
            item_ids: ['i1', 'i2', 'i3', 'i4'],
            algorithm: 'default',
            request_id: 'req-feed',
            trace_id: 'trace-feed'
        });
        expect(res.body.feed).toEqual([
            { item_id: 'i3', score: 0.8, rank: 2 },
            { item_id: 'i2', score: 0.7, rank: 3 }
        ]);
        expect(res.body.degraded).toBe(true);
        expect(res.body.source).toBe('stale_cache');
        expect(writeStaleCache).toHaveBeenCalledWith('user_1', expect.any(Array));
    });

    it('should cap the limit at 100', async () => {
        poolQuery.mockResolvedValue({
            rows: [{ item_id: 'i1' }]
        });
        (rankWithResilience as jest.Mock).mockResolvedValue({ ranked_items: [{ item_id: 'i1', score: 1, rank: 1 }] });

        const res = await request(buildApp()).get('/feed?limit=500&offset=10');

        expect(res.status).toBe(200);
        expect(poolQuery).toHaveBeenCalledWith(
            expect.stringContaining('ORDER BY popularity_score DESC'),
            [160]
        );
        expect(res.body.limit).toBe(100);
    });

    it('should use the default source when the ranking service does not provide one', async () => {
        poolQuery.mockResolvedValue({
            rows: [{ item_id: 'i1' }]
        });
        (rankWithResilience as jest.Mock).mockResolvedValue({
            ranked_items: [{ item_id: 'i1', score: 0.5, rank: 1 }]
        });

        const res = await request(buildApp()).get('/feed');

        expect(res.status).toBe(200);
        expect(res.body.source).toBe('ranking-service');
        expect(res.body.degraded).toBe(false);
    });

    it('should not write stale cache when the ranking response has no items', async () => {
        poolQuery.mockResolvedValue({
            rows: [{ item_id: 'i1' }]
        });
        (rankWithResilience as jest.Mock).mockResolvedValue({
            ranked_items: []
        });

        const res = await request(buildApp()).get('/feed');

        expect(res.status).toBe(200);
        expect(writeStaleCache).not.toHaveBeenCalled();
    });

    it('should return an empty feed when candidate lookup fails', async () => {
        poolQuery.mockRejectedValue(new Error('db failure'));

        const res = await request(buildApp()).get('/feed');

        expect(res.status).toBe(200);
        expect(res.body).toEqual({ feed: [], total: 0, limit: 20, offset: 0 });
        expect(recordGatewayError).toHaveBeenCalledWith('feed_item_query');
        expect(rankWithResilience).not.toHaveBeenCalled();
    });

    it('should return 500 when ranking fails after candidate lookup succeeds', async () => {
        poolQuery.mockResolvedValue({
            rows: [{ item_id: 'i1' }]
        });
        (rankWithResilience as jest.Mock).mockRejectedValue(new Error('rank failed'));

        const res = await request(buildApp()).get('/feed');

        expect(res.status).toBe(500);
        expect(res.body.error).toBe('Internal Server Error');
        expect(recordGatewayError).toHaveBeenCalledWith('feed_controller');
    });
});
