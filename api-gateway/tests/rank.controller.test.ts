import request from 'supertest';
import express from 'express';
import { rankItems } from '../src/rank.controller';

jest.mock('../src/ranking.service', () => ({
    rankWithResilience: jest.fn(),
    writeStaleCache: jest.fn()
}));

jest.mock('../src/observability', () => ({
    recordGatewayError: jest.fn()
}));

import { rankWithResilience, writeStaleCache } from '../src/ranking.service';
import { recordGatewayError } from '../src/observability';

const app = express();
app.use(express.json());
app.use((req, _res, next) => {
    req.requestId = 'req-1';
    req.traceId = 'trace-1';
    next();
});
app.post('/rank', rankItems);

describe('POST /rank', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('should return ranked items on success', async () => {
        const mockResponse = {
            ranked_items: [
                { item_id: 'i1', score: 0.9, rank: 1 },
                { item_id: 'i2', score: 0.8, rank: 2 }
            ]
        };

        (rankWithResilience as jest.Mock).mockResolvedValue(mockResponse);

        const res = await request(app)
            .post('/rank')
            .send({
                user_id: 'u1',
                item_ids: ['i1', 'i2']
            });

        expect(res.status).toBe(200);
        expect(res.body).toEqual(mockResponse);
        expect(rankWithResilience).toHaveBeenCalledWith(
            expect.objectContaining({
                user_id: 'u1',
                item_ids: ['i1', 'i2'],
                algorithm: 'default'
            })
        );
        expect(writeStaleCache).toHaveBeenCalledWith('u1', mockResponse.ranked_items);
    });

    it('should prefer the authenticated user over the request body user_id', async () => {
        const authApp = express();
        authApp.use(express.json());
        authApp.use((req: any, _res, next) => {
            req.user = { userId: 'auth-user' };
            req.requestId = 'req-auth';
            req.traceId = 'trace-auth';
            next();
        });
        authApp.post('/rank', rankItems);

        (rankWithResilience as jest.Mock).mockResolvedValue({ ranked_items: [] });

        const res = await request(authApp)
            .post('/rank')
            .send({
                user_id: 'body-user',
                item_ids: ['i1'],
                algorithm: 'ml-v2'
            });

        expect(res.status).toBe(200);
        expect(rankWithResilience).toHaveBeenCalledWith({
            user_id: 'auth-user',
            item_ids: ['i1'],
            algorithm: 'ml-v2',
            request_id: 'req-auth',
            trace_id: 'trace-auth'
        });
    });

    it('should return 400 if input is invalid', async () => {
        const res = await request(app)
            .post('/rank')
            .send({
                user_id: 'u1'
                // Missing item_ids
            });

        expect(res.status).toBe(400);
        expect(res.body).toHaveProperty('error');
        expect(rankWithResilience).not.toHaveBeenCalled();
    });

    it('should return 400 when user_id is missing', async () => {
        const res = await request(app)
            .post('/rank')
            .send({
                item_ids: ['i1']
            });

        expect(res.status).toBe(400);
        expect(rankWithResilience).not.toHaveBeenCalled();
    });

    it('should return 400 when item_ids is not an array', async () => {
        const res = await request(app)
            .post('/rank')
            .send({
                user_id: 'u1',
                item_ids: 'i1'
            });

        expect(res.status).toBe(400);
        expect(rankWithResilience).not.toHaveBeenCalled();
    });

    it('should not write stale cache when the ranking response is empty', async () => {
        (rankWithResilience as jest.Mock).mockResolvedValue({ ranked_items: [] });

        const res = await request(app)
            .post('/rank')
            .send({
                user_id: 'u1',
                item_ids: ['i1']
            });

        expect(res.status).toBe(200);
        expect(writeStaleCache).not.toHaveBeenCalled();
    });

    it('should return 500 if ranking logic fails', async () => {
        (rankWithResilience as jest.Mock).mockRejectedValue(new Error('gRPC Error'));

        const res = await request(app)
            .post('/rank')
            .send({
                user_id: 'u1',
                item_ids: ['i1']
            });

        expect(res.status).toBe(500);
        expect(res.body).toHaveProperty('error', 'Internal Server Error');
        expect(recordGatewayError).toHaveBeenCalledWith('rank_controller');
    });
});
