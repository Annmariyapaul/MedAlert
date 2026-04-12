#!/usr/bin/env python3
"""
Migration script for MedAlert: Add notes column to medicines table
Run this after updating the codebase to persist existing schema changes
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def migrate_add_notes():
    """Add notes column to medicines table if it doesn't exist"""
    
    try:
        db = pymysql.connect(
            host=os.getenv("DB_HOST"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME"),
            port=int(os.getenv("DB_PORT")),
            charset='utf8mb4'
        )
        
        cursor = db.cursor()
        
        print("🔄 Checking if notes column exists...")
        cursor.execute("""
            SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_NAME='medicines' AND COLUMN_NAME='notes'
        """)
        
        if cursor.fetchone():
            print("✓ Notes column already exists - skipping")
            return
        
        print("📝 Adding notes column to medicines table...")
        cursor.execute("""
            ALTER TABLE medicines 
            ADD COLUMN notes TEXT 
            AFTER stock
        """)
        
        db.commit()
        print("✅ Migration successful: notes column added to medicines table")
        
    except pymysql.Error as e:
        print(f"❌ Database error: {e.args[1] if len(e.args) > 1 else str(e)}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False
    finally:
        db.close()
    
    return True

if __name__ == "__main__":
    success = migrate_add_notes()
    exit(0 if success else 1)
