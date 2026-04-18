jest.mock('pg', () => {
    const query = jest.fn();
    const end = jest.fn();
    return {
        Pool: jest.fn().mockImplementation(() => ({
            query,
            end
        })),
        __query: query,
        __end: end
    };
});

import express from 'express';
import request from 'supertest';
import { getCategories, getItemById, getItems } from '../src/items.controller';

const pgModule = jest.requireMock('pg') as { __query: jest.Mock };
const poolQuery = pgModule.__query;

const app = express();
app.get('/items', getItems);
app.get('/items/:id', getItemById);
app.get('/categories', getCategories);

describe('items.controller', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    describe('GET /items', () => {
        it('should return items with default pagination and sorting', async () => {
            poolQuery
                .mockResolvedValueOnce({
                    rows: [{ item_id: 'i1', category: 'books', popularity_score: 10, created_at: '2024-01-01' }]
                })
                .mockResolvedValueOnce({
                    rows: [{ total: '1' }]
                });

            const res = await request(app).get('/items');

            expect(res.status).toBe(200);
            expect(poolQuery).toHaveBeenNthCalledWith(
                1,
                expect.stringContaining('ORDER BY popularity_score DESC LIMIT $1 OFFSET $2'),
                [50, 0]
            );
            expect(res.body.total).toBe(1);
            expect(res.body.sort).toBe('popularity_score');
            expect(res.body.order).toBe('DESC');
        });

        it('should apply category filtering and normalize invalid sort values', async () => {
            poolQuery
                .mockResolvedValueOnce({ rows: [] })
                .mockResolvedValueOnce({ rows: [{ total: '0' }] });

            const res = await request(app).get('/items?category=books&sort=unsupported&order=asc');

            expect(res.status).toBe(200);
            expect(poolQuery).toHaveBeenNthCalledWith(
                1,
                expect.stringContaining('WHERE category = $1'),
                ['books', 50, 0]
            );
            expect(res.body.sort).toBe('popularity_score');
            expect(res.body.order).toBe('ASC');
        });

        it('should cap the limit at 200', async () => {
            poolQuery
                .mockResolvedValueOnce({ rows: [] })
                .mockResolvedValueOnce({ rows: [{ total: '0' }] });

            const res = await request(app).get('/items?limit=1000&offset=5&sort=item_id&order=desc');

            expect(res.status).toBe(200);
            expect(poolQuery).toHaveBeenNthCalledWith(
                1,
                expect.stringContaining('ORDER BY item_id DESC'),
                [200, 5]
            );
        });

        it('should return 500 when item lookup fails', async () => {
            poolQuery.mockRejectedValue(new Error('query failed'));

            const res = await request(app).get('/items');

            expect(res.status).toBe(500);
            expect(res.body.error).toBe('Failed to fetch items');
        });
    });

    describe('GET /items/:id', () => {
        it('should return an item when it exists', async () => {
            poolQuery.mockResolvedValue({
                rows: [{ item_id: 'i1', category: 'books', popularity_score: 1, created_at: '2024-01-01' }]
            });

            const res = await request(app).get('/items/i1');

            expect(res.status).toBe(200);
            expect(res.body.item.item_id).toBe('i1');
        });

        it('should return 404 when the item does not exist', async () => {
            poolQuery.mockResolvedValue({ rows: [] });

            const res = await request(app).get('/items/missing');

            expect(res.status).toBe(404);
            expect(res.body.error).toBe('Item not found');
        });

        it('should return 500 when single-item lookup fails', async () => {
            poolQuery.mockRejectedValue(new Error('query failed'));

            const res = await request(app).get('/items/i1');

            expect(res.status).toBe(500);
            expect(res.body.error).toBe('Failed to fetch item');
        });
    });

    describe('GET /categories', () => {
        it('should return ordered categories', async () => {
            poolQuery.mockResolvedValue({
                rows: [{ category: 'books' }, { category: 'music' }]
            });

            const res = await request(app).get('/categories');

            expect(res.status).toBe(200);
            expect(res.body).toEqual({ categories: ['books', 'music'] });
        });

        it('should return 500 when category lookup fails', async () => {
            poolQuery.mockRejectedValue(new Error('query failed'));

            const res = await request(app).get('/categories');

            expect(res.status).toBe(500);
            expect(res.body.error).toBe('Failed to fetch categories');
        });
    });
});
