import { Request, Response } from 'express';
import { client } from './grpc.client';

export const rankItems = async (req: Request, res: Response) => {
    try {
        const { user_id, item_ids, algorithm } = req.body;

        if (!user_id || !item_ids || !Array.isArray(item_ids)) {
            return res.status(400).json({ error: 'Invalid input. user_id and item_ids (array) are required.' });
        }

        const request = {
            user_id,
            item_ids,
            algorithm: algorithm || 'default'
        };

        client.Rank(request, (err: any, response: any) => {
            if (err) {
                console.error('gRPC Error:', err);
                return res.status(500).json({ error: 'Internal Server Error', details: err.message });
            }
            
            res.json(response);
        });

    } catch (error) {
        console.error('Controller Error:', error);
        res.status(500).json({ error: 'Internal Server Error' });
    }
};
