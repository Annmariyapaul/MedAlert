#!/usr/bin/env python3
"""
Migration script to add sessions table to existing MedAlert databases.
Run this once to upgrade your database schema.

Usage: python migrate_sessions.py
"""

import pymysql
from dotenv import load_dotenv
import os

load_dotenv()

def migrate_add_sessions_table():
    """Add the sessions table to store persistent sessions."""
    db = pymysql.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        port=int(os.getenv("DB_PORT")),
        charset="utf8mb4",
        autocommit=False
    )
    
    try:
        cur = db.cursor()
        
        # Check if sessions table already exists
        cur.execute("""
            SELECT COUNT(*) as count
            FROM information_schema.TABLES 
            WHERE TABLE_NAME = 'sessions' AND TABLE_SCHEMA = %s
        """, (os.getenv("DB_NAME"),))
        
        result = cur.fetchone()
        if result and result[0] > 0:
            print("✓ Sessions table already exists. No migration needed.")
            return
        
        # Create sessions table
        print("Creating sessions table...")
        cur.execute("""
            CREATE TABLE sessions (
                session_id VARCHAR(36) PRIMARY KEY,
                user_id INT NOT NULL,
                username VARCHAR(100) NOT NULL,
                email VARCHAR(150) NOT NULL,
                role VARCHAR(50) NOT NULL,
                expires_at DATETIME NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_user_id (user_id),
                INDEX idx_expires_at (expires_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        db.commit()
        print("✓ Sessions table created successfully!")
        print("\n✅ Migration complete. Your sessions are now persistent across Flask restarts.")
        
    except pymysql.Error as e:
        db.rollback()
        print(f"✗ Database error: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    print("─" * 60)
    print("MedAlert Session Storage Migration")
    print("─" * 60)
    
    try:
        migrate_add_sessions_table()
    except Exception as e:
        print(f"\n✗ Migration failed: {e}")
        exit(1)
