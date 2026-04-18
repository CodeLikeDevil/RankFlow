import express from 'express';
import request from 'supertest';
import jwt from 'jsonwebtoken';
import { login, requireAuth } from '../src/auth';

const app = express();
app.use(express.json());
app.post('/auth/login', login);
app.get('/protected', requireAuth, (req: any, res) => {
    res.json({ userId: req.user.userId });
});

describe('auth', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('should login successfully and return a signed token', async () => {
        const res = await request(app)
            .post('/auth/login')
            .send({ user_id: 'user_1', password: 'demo123' });

        expect(res.status).toBe(200);
        expect(res.body.user_id).toBe('user_1');
        expect(res.body).toHaveProperty('token');

        const decoded = jwt.verify(
            res.body.token,
            process.env.JWT_SECRET || 'dev-secret-change-in-production',
            {
                issuer: process.env.JWT_ISSUER || 'rankflow-api-gateway',
                audience: process.env.JWT_AUDIENCE || 'rankflow-clients'
            }
        ) as { userId: string };

        expect(decoded.userId).toBe('user_1');
    });

    it('should reject login when credentials are incomplete', async () => {
        const res = await request(app)
            .post('/auth/login')
            .send({ user_id: 'user_1' });

        expect(res.status).toBe(400);
        expect(res.body.error).toMatch(/required/i);
    });

    it('should reject login when the password is invalid', async () => {
        const res = await request(app)
            .post('/auth/login')
            .send({ user_id: 'user_1', password: 'wrong-password' });

        expect(res.status).toBe(401);
        expect(res.body.error).toBe('Invalid credentials');
    });

    it('should reject access when the authorization header is missing', async () => {
        const res = await request(app).get('/protected');

        expect(res.status).toBe(401);
        expect(res.body.error).toMatch(/Bearer token required/);
    });

    it('should reject access when the authorization header is malformed', async () => {
        const res = await request(app)
            .get('/protected')
            .set('Authorization', 'Token abc');

        expect(res.status).toBe(401);
        expect(res.body.error).toMatch(/Bearer token required/);
    });

    it('should reject access when the token is invalid', async () => {
        const res = await request(app)
            .get('/protected')
            .set('Authorization', 'Bearer invalid-token');

        expect(res.status).toBe(401);
        expect(res.body.error).toMatch(/Invalid or expired token/);
    });

    it('should allow access when the token is valid', async () => {
        const token = jwt.sign(
            { userId: 'user_99' },
            process.env.JWT_SECRET || 'dev-secret-change-in-production',
            {
                expiresIn: '1h',
                issuer: process.env.JWT_ISSUER || 'rankflow-api-gateway',
                audience: process.env.JWT_AUDIENCE || 'rankflow-clients'
            }
        );

        const res = await request(app)
            .get('/protected')
            .set('Authorization', `Bearer ${token}`);

        expect(res.status).toBe(200);
        expect(res.body).toEqual({ userId: 'user_99' });
    });
});
