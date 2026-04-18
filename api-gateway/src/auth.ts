import { Request, Response } from 'express';
import jwt from 'jsonwebtoken';

const JWT_SECRET = process.env.JWT_SECRET || 'dev-secret-change-in-production';
const JWT_EXPIRES_IN = process.env.JWT_EXPIRES_IN || '24h';
const JWT_ISSUER = process.env.JWT_ISSUER || 'rankflow-api-gateway';
const JWT_AUDIENCE = process.env.JWT_AUDIENCE || 'rankflow-clients';

// Simple password for demo - in production use proper user auth
const DEMO_PASSWORD = process.env.AUTH_PASSWORD || 'demo123';

export interface AuthenticatedRequest extends Request {
    user?: {
        userId: string;
    };
}

/**
 * POST /auth/login
 * Authenticate user and return JWT token
 * Body: { user_id: string, password: string }
 */
export const login = (req: Request, res: Response) => {
    const { user_id, password } = req.body;

    if (!user_id || !password) {
        return res.status(400).json({ error: 'user_id and password are required' });
    }

    // Simple demo auth - in production, verify against database
    if (password !== DEMO_PASSWORD) {
        return res.status(401).json({ error: 'Invalid credentials' });
    }

    const token = jwt.sign(
        { userId: user_id },
        JWT_SECRET,
        {
            expiresIn: JWT_EXPIRES_IN,
            issuer: JWT_ISSUER,
            audience: JWT_AUDIENCE
        }
    );

    return res.json({
        token,
        user_id,
        expires_in: JWT_EXPIRES_IN
    });
};

/**
 * Middleware to require authentication
 */
export const requireAuth = (req: AuthenticatedRequest, res: Response, next: any) => {
    const authHeader = req.headers.authorization;

    if (!authHeader || !authHeader.startsWith('Bearer ')) {
        return res.status(401).json({ error: 'Unauthorized - Bearer token required' });
    }

    const token = authHeader.substring(7);

    try {
        const decoded = jwt.verify(token, JWT_SECRET, {
            issuer: JWT_ISSUER,
            audience: JWT_AUDIENCE
        }) as { userId: string };
        req.user = { userId: decoded.userId };
        next();
    } catch (error) {
        return res.status(401).json({ error: 'Unauthorized - Invalid or expired token' });
    }
};
