import { Response } from 'express';
import { AuthenticatedRequest } from './auth';
import { rankWithResilience, writeStaleCache } from './ranking.service';
import { recordGatewayError } from './observability';

export const rankItems = async (req: AuthenticatedRequest, res: Response) => {
    try {
        const { item_ids, algorithm } = req.body;
        const userId = req.user?.userId || req.body.user_id;

        if (!userId || !item_ids || !Array.isArray(item_ids)) {
            return res.status(400).json({ error: 'Invalid input. user_id and item_ids (array) are required.' });
        }

        const request = {
            user_id: userId,
            item_ids,
            algorithm: algorithm || 'default',
            request_id: req.requestId,
            trace_id: req.traceId
        };

        const response = await rankWithResilience(request);
        if (response.ranked_items?.length) {
            await writeStaleCache(userId, response.ranked_items);
        }
        res.json(response);
    } catch (error) {
        recordGatewayError('rank_controller');
        res.status(500).json({ error: 'Internal Server Error' });
    }
};
