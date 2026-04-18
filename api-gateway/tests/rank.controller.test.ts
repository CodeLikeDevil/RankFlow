import request from 'supertest';
import express from 'express';
import { rankItems } from '../src/rank.controller';

jest.mock('../src/ranking.service', () => ({
    rankWithResilience: jest.fn(),
    writeStaleCache: jest.fn()
}));

import { rankWithResilience, writeStaleCache } from '../src/ranking.service';

const app = express();
app.use(express.json());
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
    });
});
