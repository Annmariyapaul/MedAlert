#!/usr/bin/env python3
"""
Migration: Add pattern_info JSON column to medicines table

This allows storing complex scheduling patterns:
- Alternate days
- Weekly on specific days  
- Custom schedule (Mon/Wed/Fri, etc.)
- Every N days
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def run_migration():
    try:
        conn = pymysql.connect(
            host=os.getenv("DB_HOST"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME"),
            port=int(os.getenv("DB_PORT")),
            charset="utf8mb4",
            autocommit=False
        )
        
        cur = conn.cursor()
        
        # Check if column already exists
        cur.execute("""
            SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_NAME='medicines' AND COLUMN_NAME='pattern_info'
        """)
        
        if cur.fetchone():
            print("✓ Column 'pattern_info' already exists")
            return True
        
        # Add the column
        print("🔧 Adding pattern_info column to medicines table...")
        cur.execute("""
            ALTER TABLE medicines 
            ADD COLUMN pattern_info JSON DEFAULT NULL 
            AFTER frequency
        """)
        
        # Also increase frequency varchar size
        cur.execute("""
            ALTER TABLE medicines 
            MODIFY COLUMN frequency VARCHAR(100)
        """)
        
        conn.commit()
        print("✓ Migration completed successfully")
        print("  - Added pattern_info JSON column")
        print("  - Increased frequency VARCHAR to 100")
        return True
        
    except Exception as e:
        print(f"✗ Migration failed: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()

if __name__ == "__main__":
    if run_migration():
        exit(0)
    else:
        exit(1)
