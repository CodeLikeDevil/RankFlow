import express from 'express';
import dotenv from 'dotenv';
import { rankItems } from './rank.controller';
import { getFeed } from './feed.controller';
import { getItems, getItemById, getCategories } from './items.controller';
import { login, requireAuth } from './auth';
import { loggingMiddleware, logEvent, metricsHandler, requestContextMiddleware } from './observability';
import { redisRateLimit } from './rate-limit';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 3000;

app.use(express.json());
app.use(requestContextMiddleware);
app.use(loggingMiddleware);

// Health Check
app.get('/health', (req, res) => {
    res.json({ status: 'ok', timestamp: new Date().toISOString() });
});
app.get('/metrics', metricsHandler);

// Authentication
app.post('/auth/login', login);

// Public endpoints - Items catalog
app.get('/items', getItems);
app.get('/items/:id', getItemById);
app.get('/categories', getCategories);

// Protected endpoints - Personalized ranking and feed
app.get('/feed', requireAuth, redisRateLimit, getFeed);
app.post('/rank', requireAuth, redisRateLimit, rankItems);

app.listen(PORT, () => {
    logEvent('api_gateway_started', {
        port: PORT,
        healthcheck: `http://localhost:${PORT}/health`
    });
});
