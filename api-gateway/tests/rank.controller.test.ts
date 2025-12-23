import request from 'supertest';
import express from 'express';
import { rankItems } from '../src/rank.controller';

// Mock the gRPC client
jest.mock('../src/grpc.client', () => ({
    client: {
        Rank: jest.fn()
    }
}));

import { client } from '../src/grpc.client';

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

        // Mock gRPC success callback
        (client.Rank as jest.Mock).mockImplementation((req, callback) => {
            callback(null, mockResponse);
        });

        const res = await request(app)
            .post('/rank')
            .send({
                user_id: 'u1',
                item_ids: ['i1', 'i2']
            });

        expect(res.status).toBe(200);
        expect(res.body).toEqual(mockResponse);
        expect(client.Rank).toHaveBeenCalledWith(
            expect.objectContaining({
                user_id: 'u1',
                item_ids: ['i1', 'i2'],
                algorithm: 'default'
            }),
            expect.any(Function)
        );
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
        expect(client.Rank).not.toHaveBeenCalled();
    });

    it('should return 500 if gRPC fails', async () => {
        // Mock gRPC error callback
        (client.Rank as jest.Mock).mockImplementation((req, callback) => {
            callback(new Error('gRPC Error'), null);
        });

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
