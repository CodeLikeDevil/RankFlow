import { Request, Response } from 'express';
import { AuthenticatedRequest } from './auth';
import { Pool } from 'pg';
import { rankWithResilience, writeStaleCache } from './ranking.service';
import { recordGatewayError } from './observability';

const pool = new Pool({
    host: process.env.POSTGRES_HOST || 'localhost',
    port: parseInt(process.env.POSTGRES_PORT || '5432'),
    database: process.env.POSTGRES_DB || 'rankflow',
    user: process.env.POSTGRES_USER || 'postgres',
    password: process.env.POSTGRES_PASSWORD || 'postgres',
});

/**
 * GET /feed
 * Returns a personalized ranked feed for the authenticated user
 * Query params:
 *   - limit: number of items to return (default: 20)
 *   - offset: pagination offset (default: 0)
 *   - category: filter by category (optional)
 */
export const getFeed = async (req: AuthenticatedRequest, res: Response) => {
    try {
        const userId = req.user?.userId;
        if (!userId) {
            return res.status(401).json({ error: 'Unauthorized' });
        }

        const limit = Math.min(parseInt(req.query.limit as string) || 20, 100);
        const offset = parseInt(req.query.offset as string) || 0;
        const category = req.query.category as string;

        // Fetch item IDs from database
        const itemIds = await fetchItemIds(category, limit + offset + 50);
        
        if (itemIds.length === 0) {
            return res.json({ feed: [], total: 0, limit, offset });
        }

        // Request ranking from gRPC service
        const request = {
            user_id: userId,
            item_ids: itemIds,
            algorithm: 'default',
            request_id: req.requestId,
            trace_id: req.traceId
        };

        const response = await rankWithResilience(request);
        if (response.ranked_items?.length) {
            await writeStaleCache(userId, response.ranked_items);
        }

        const paginatedFeed = response.ranked_items.slice(offset, offset + limit);

        return res.json({
            feed: paginatedFeed,
            total: response.ranked_items.length,
            limit,
            offset,
            degraded: Boolean(response.degraded),
            source: response.source || 'ranking-service'
        });

    } catch (error) {
        recordGatewayError('feed_controller');
        return res.status(500).json({ error: 'Internal Server Error' });
    }
};

/**
 * Fetch item IDs from database with optional category filter
 */
async function fetchItemIds(category?: string, limit: number = 100): Promise<string[]> {
    try {
        let query = 'SELECT item_id FROM items';
        const params: any[] = [];
        
        if (category) {
            query += ' WHERE category = $1';
            params.push(category);
        }
        
        query += ' ORDER BY popularity_score DESC, created_at DESC LIMIT $' + (params.length + 1);
        params.push(limit);

        const result = await pool.query(query, params);
        return result.rows.map(row => row.item_id);
    } catch (error) {
        recordGatewayError('feed_item_query');
        return [];
    }
}
