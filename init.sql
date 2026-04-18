CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS items (
    item_id VARCHAR(50) PRIMARY KEY,
    category VARCHAR(50),
    popularity_score DECIMAL(10, 2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_item_history (
    id SERIAL PRIMARY KEY,
    event_id UUID UNIQUE DEFAULT gen_random_uuid(),
    user_id VARCHAR(50) REFERENCES users(user_id),
    item_id VARCHAR(50) REFERENCES items(item_id),
    interaction_type VARCHAR(20),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_item_affinity (
    user_id VARCHAR(50) REFERENCES users(user_id),
    item_id VARCHAR(50) REFERENCES items(item_id),
    interaction_score DECIMAL(12, 4) DEFAULT 0,
    PRIMARY KEY (user_id, item_id)
);

CREATE TABLE IF NOT EXISTS ranking_algorithms (
    algorithm_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(50),
    weights JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed Data
INSERT INTO users (user_id, name) VALUES 
('u1', 'Alice'),
('u2', 'Bob'),
('u3', 'Charlie')
ON CONFLICT DO NOTHING;

INSERT INTO items (item_id, category, popularity_score, created_at) VALUES
('i1', 'electronics', 0.9, NOW()),
('i2', 'books', 0.5, NOW() - INTERVAL '10 days'),
('i3', 'clothing', 0.7, NOW() - INTERVAL '2 days'),
('i4', 'electronics', 0.8, NOW() - INTERVAL '5 days'),
('i5', 'books', 0.3, NOW() - INTERVAL '60 days')
ON CONFLICT DO NOTHING;

INSERT INTO user_item_history (event_id, user_id, item_id, interaction_type) VALUES
(gen_random_uuid(), 'u1', 'i1', 'click'),
(gen_random_uuid(), 'u1', 'i2', 'view'),
(gen_random_uuid(), 'u2', 'i1', 'click'),
(gen_random_uuid(), 'u2', 'i3', 'purchase')
ON CONFLICT DO NOTHING;
