import { Request, Response } from 'express';
import { Pool } from 'pg';
import dotenv from 'dotenv';

dotenv.config();

// PostgreSQL connection pool
const pool = new Pool({
    host: process.env.POSTGRES_HOST || 'localhost',
    port: parseInt(process.env.POSTGRES_PORT || '5432'),
    database: process.env.POSTGRES_DB || 'rankflow',
    user: process.env.POSTGRES_USER || 'postgres',
    password: process.env.POSTGRES_PASSWORD || 'postgres',
    max: 20,
    idleTimeoutMillis: 30000,
    connectionTimeoutMillis: 2000,
});

export interface Item {
    item_id: string;
    category: string;
    popularity_score: number;
    created_at: Date;
}

/**
 * GET /items
 * Fetch items with filtering, sorting, and pagination
 * Query params:
 *   - category: filter by category
 *   - limit: number of items (default: 50, max: 200)
 *   - offset: pagination offset (default: 0)
 *   - sort: sort field (popularity, created_at) default: popularity
 *   - order: asc or desc (default: desc)
 */
export const getItems = async (req: Request, res: Response) => {
    try {
        const category = req.query.category as string;
        const limit = Math.min(parseInt(req.query.limit as string) || 50, 200);
        const offset = parseInt(req.query.offset as string) || 0;
        const sort = (req.query.sort as string) || 'popularity_score';
        const order = (req.query.order as string) || 'desc';

        // Validate sort field
        const allowedSortFields = ['popularity_score', 'created_at', 'item_id'];
        const sortField = allowedSortFields.includes(sort) ? sort : 'popularity_score';
        const sortOrder = order.toLowerCase() === 'asc' ? 'ASC' : 'DESC';

        // Build query
        let query = 'SELECT item_id, category, popularity_score, created_at FROM items';
        const params: any[] = [];
        
        if (category) {
            query += ' WHERE category = $1';
            params.push(category);
        }
        
        query += ` ORDER BY ${sortField} ${sortOrder} LIMIT $${params.length + 1} OFFSET $${params.length + 2}`;
        params.push(limit, offset);

        const result = await pool.query(query, params);

        // Get total count
        let countQuery = 'SELECT COUNT(*) as total FROM items';
        const countParams: any[] = [];
        if (category) {
            countQuery += ' WHERE category = $1';
            countParams.push(category);
        }
        const countResult = await pool.query(countQuery, countParams);
        const total = parseInt(countResult.rows[0].total);

        return res.json({
            items: result.rows,
            total,
            limit,
            offset,
            sort: sortField,
            order: sortOrder
        });

    } catch (error) {
        console.error('Items fetch error:', error);
        return res.status(500).json({ error: 'Failed to fetch items' });
    }
};

/**
 * GET /items/:id
 * Fetch a single item by ID
 */
export const getItemById = async (req: Request, res: Response) => {
    try {
        const itemId = req.params.id;

        const result = await pool.query(
            'SELECT item_id, category, popularity_score, created_at FROM items WHERE item_id = $1',
            [itemId]
        );

        if (result.rows.length === 0) {
            return res.status(404).json({ error: 'Item not found' });
        }

        return res.json({ item: result.rows[0] });

    } catch (error) {
        console.error('Item fetch error:', error);
        return res.status(500).json({ error: 'Failed to fetch item' });
    }
};

/**
 * GET /categories
 * Fetch all unique categories
 */
export const getCategories = async (req: Request, res: Response) => {
    try {
        const result = await pool.query(
            'SELECT DISTINCT category FROM items ORDER BY category'
        );

        const categories = result.rows.map(row => row.category);

        return res.json({ categories });

    } catch (error) {
        console.error('Categories fetch error:', error);
        return res.status(500).json({ error: 'Failed to fetch categories' });
    }
};

// Graceful shutdown
process.on('SIGTERM', async () => {
    await pool.end();
});
