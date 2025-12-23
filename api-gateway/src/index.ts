import express from 'express';
import dotenv from 'dotenv';
import { rankItems } from './rank.controller';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 3000;

app.use(express.json());

// Health Check
app.get('/health', (req, res) => {
    res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// Rank Endpoint
app.post('/rank', rankItems);

app.listen(PORT, () => {
    console.log(`API Gateway running on port ${PORT}`);
});
