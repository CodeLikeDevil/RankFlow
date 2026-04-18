#!/usr/bin/env python3
"""
Mock Data Seeder for RankFlow
Generates realistic users, items, and interaction history for demo purposes
"""

import psycopg2
import random
import os
from datetime import datetime, timedelta
from typing import List, Tuple

# Categories and their item pools
CATEGORIES = {
    "electronics": ["Laptop", "Phone", "Tablet", "Headphones", "Camera", "Smartwatch", "Speaker", "Monitor"],
    "books": ["Python Guide", "System Design", "Data Structures", "Machine Learning", "Web Development", "DevOps", "Leadership", "Startups"],
    "clothing": ["T-Shirt", "Jeans", "Jacket", "Sneakers", "Hoodie", "Dress", "Sweater", "Shoes"],
    "food": ["Pizza", "Burger", "Sushi", "Pasta", "Salad", "Tacos", "Ramen", "Sandwich"],
    "home": ["Chair", "Desk", "Lamp", "Bed", "Sofa", "Table", "Shelf", "Mirror"]
}

USER_NAMES = [
    "Alice Johnson", "Bob Smith", "Charlie Brown", "Diana Prince", "Eve Davis",
    "Frank Miller", "Grace Lee", "Henry Zhang", "Ivy Chen", "Jack Wilson",
    "Kate Martinez", "Leo Taylor", "Maya Patel", "Noah Kim", "Olivia White",
    "Paul Anderson", "Quinn Harris", "Rachel Green", "Sam Robinson", "Tina Wang"
]

INTERACTION_TYPES = ["view", "click", "like", "purchase"]


def get_db_connection():
    """Create PostgreSQL connection"""
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        database=os.getenv("POSTGRES_DB", "rankflow"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        port=int(os.getenv("POSTGRES_PORT", "5432"))
    )


def generate_users(count: int) -> List[Tuple[str, str]]:
    """Generate user records"""
    users = []
    for i in range(1, count + 1):
        user_id = f"user_{i}"
        name = USER_NAMES[i % len(USER_NAMES)] if i <= len(USER_NAMES) else f"User {i}"
        users.append((user_id, name))
    return users


def generate_items(count: int) -> List[Tuple[str, str, float, datetime]]:
    """Generate item records with category, popularity, and creation date"""
    items = []
    all_categories = list(CATEGORIES.keys())
    
    for i in range(1, count + 1):
        item_id = f"item_{i}"
        category = random.choice(all_categories)
        
        # Random popularity between 0.1 and 1.0, skewed toward lower values
        popularity = round(random.betavariate(2, 5), 2)
        
        # Items created within last 180 days, more recent items more likely
        days_ago = int(random.betavariate(2, 5) * 180)
        created_at = datetime.now() - timedelta(days=days_ago)
        
        items.append((item_id, category, popularity, created_at))
    
    return items


def generate_interactions(user_count: int, item_count: int, interaction_count: int) -> List[Tuple[str, str, str, datetime]]:
    """Generate user-item interaction history"""
    interactions = []
    
    # Interaction weights: view > click > like > purchase
    weights = [0.5, 0.3, 0.15, 0.05]
    
    for _ in range(interaction_count):
        user_id = f"user_{random.randint(1, user_count)}"
        item_id = f"item_{random.randint(1, item_count)}"
        interaction_type = random.choices(INTERACTION_TYPES, weights=weights)[0]
        
        # Interactions within last 90 days
        days_ago = random.randint(0, 90)
        timestamp = datetime.now() - timedelta(days=days_ago, hours=random.randint(0, 23))
        
        interactions.append((user_id, item_id, interaction_type, timestamp))
    
    return interactions


def seed_database(user_count: int = 50, item_count: int = 200, interaction_count: int = 5000):
    """Main seeding function"""
    print("🌱 Starting database seeding...")
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Clear existing data
        print("🗑️  Clearing existing data...")
        cursor.execute("TRUNCATE user_item_history, user_item_affinity, users, items CASCADE")
        
        # Insert users
        print(f"👥 Inserting {user_count} users...")
        users = generate_users(user_count)
        cursor.executemany(
            "INSERT INTO users (user_id, name) VALUES (%s, %s)",
            users
        )
        
        # Insert items
        print(f"📦 Inserting {item_count} items...")
        items = generate_items(item_count)
        cursor.executemany(
            "INSERT INTO items (item_id, category, popularity_score, created_at) VALUES (%s, %s, %s, %s)",
            items
        )
        
        # Insert interactions
        print(f"💫 Inserting {interaction_count} interactions...")
        interactions = generate_interactions(user_count, item_count, interaction_count)
        cursor.executemany(
            """
            INSERT INTO user_item_history (user_id, item_id, interaction_type, timestamp)
            VALUES (%s, %s, %s, %s)
            """,
            interactions
        )
        
        # Compute affinity scores
        print("🔢 Computing user-item affinity scores...")
        cursor.execute("""
            INSERT INTO user_item_affinity (user_id, item_id, interaction_score)
            SELECT 
                user_id, 
                item_id,
                SUM(
                    CASE interaction_type
                        WHEN 'view' THEN 0.1
                        WHEN 'click' THEN 1.0
                        WHEN 'like' THEN 2.0
                        WHEN 'purchase' THEN 5.0
                        ELSE 0
                    END
                ) as score
            FROM user_item_history
            GROUP BY user_id, item_id
            ON CONFLICT (user_id, item_id) 
            DO UPDATE SET interaction_score = EXCLUDED.interaction_score
        """)
        
        # Update item popularity based on interactions
        print("📈 Updating item popularity scores...")
        cursor.execute("""
            UPDATE items i
            SET popularity_score = COALESCE(
                (
                    SELECT SUM(
                        CASE h.interaction_type
                            WHEN 'view' THEN 0.1
                            WHEN 'click' THEN 0.5
                            WHEN 'like' THEN 1.0
                            WHEN 'purchase' THEN 2.0
                            ELSE 0
                        END
                    )
                    FROM user_item_history h
                    WHERE h.item_id = i.item_id
                ), 
                i.popularity_score
            )
        """)
        
        conn.commit()
        
        # Print statistics
        cursor.execute("SELECT COUNT(*) FROM users")
        user_total = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM items")
        item_total = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM user_item_history")
        interaction_total = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM user_item_affinity")
        affinity_total = cursor.fetchone()[0]
        
        print("\n✅ Seeding completed successfully!")
        print(f"   Users: {user_total}")
        print(f"   Items: {item_total}")
        print(f"   Interactions: {interaction_total}")
        print(f"   User-Item Affinities: {affinity_total}")
        
    except Exception as e:
        conn.rollback()
        print(f"❌ Error during seeding: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Seed RankFlow database with mock data")
    parser.add_argument("--users", type=int, default=50, help="Number of users to generate")
    parser.add_argument("--items", type=int, default=200, help="Number of items to generate")
    parser.add_argument("--interactions", type=int, default=5000, help="Number of interactions to generate")
    
    args = parser.parse_args()
    
    seed_database(args.users, args.items, args.interactions)
