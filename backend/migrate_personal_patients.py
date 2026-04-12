#!/usr/bin/env python3
"""
Migration script to create personal patient records for all existing users.
Run this once to set up personal medicine support for users registered before this feature.
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return pymysql.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        port=int(os.getenv("DB_PORT")),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False
    )


def migrate():
    """Create personal patient records for all users without one."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Get all users who don't have a personal patient record
        # Use COLLATE to handle collation mismatch between tables
        cur.execute("""
            SELECT u.user_id, u.username
            FROM users u
            LEFT JOIN patients p ON p.name = CONCAT('[Personal] ', u.username) COLLATE utf8mb4_unicode_ci
            WHERE p.patient_id IS NULL
        """)
        
        users = cur.fetchall()
        
        if not users:
            print("✓ All users already have personal patient records")
            return
        
        print(f"🔄 Creating personal patient records for {len(users)} users...")
        
        for user in users:
            user_id = user["user_id"]
            username = user["username"]
            
            try:
                # Create personal patient record
                cur.execute("""
                    INSERT INTO patients (name, age, gender, blood_group)
                    VALUES (%s, %s, %s, %s)
                """, (f"[Personal] {username}", 0, "N/A", "N/A"))
                db.commit()
                print(f"  ✓ Created personal patient for user {username} (ID={user_id})")
            except Exception as e:
                db.rollback()
                print(f"  ✗ Failed for user {username}: {e}")
        
        print("✓ Migration complete")
        
    finally:
        db.close()


if __name__ == "__main__":
    migrate()
