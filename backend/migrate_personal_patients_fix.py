#!/usr/bin/env python3
"""
Migration script to add user_id and is_personal columns to patients table.
This fixes the fragile [Personal] username naming convention.

Usage: python migrate_personal_patients_fix.py
"""

import pymysql
from dotenv import load_dotenv
import os
import re

load_dotenv()

def migrate_personal_patients():
    """Add user_id and is_personal columns, populate existing personal patients."""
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
        
        # Check if columns already exist
        cur.execute("DESCRIBE patients")
        columns = {row[0] for row in cur.fetchall()}
        
        user_id_exists = 'user_id' in columns
        is_personal_exists = 'is_personal' in columns
        
        if user_id_exists and is_personal_exists:
            print("✓ Migration already complete. Columns exist.")
            return
        
        # Add user_id column if needed
        if not user_id_exists:
            print("Adding user_id column to patients table...")
            cur.execute("""
                ALTER TABLE patients 
                ADD COLUMN user_id INT,
                ADD FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                ADD INDEX idx_user_id (user_id)
            """)
            print("✓ user_id column added with foreign key")
        
        # Add is_personal column if needed
        if not is_personal_exists:
            print("Adding is_personal column to patients table...")
            cur.execute("""
                ALTER TABLE patients 
                ADD COLUMN is_personal BOOLEAN DEFAULT FALSE,
                ADD INDEX idx_is_personal (is_personal)
            """)
            print("✓ is_personal column added")
        
        # Populate existing [Personal] patients with their user_id and is_personal flag
        print("\nPopulating personal patient records...")
        cur.execute("""
            SELECT patient_id, name FROM patients 
            WHERE name LIKE '[Personal] %'
        """)
        
        personal_patients = cur.fetchall()
        if personal_patients:
            for patient_id, name in personal_patients:
                # Extract username from "[Personal] {username}"
                if name.startswith("[Personal] "):
                    username = name[10:]  # Remove "[Personal] " prefix
                    
                    # Look up user by username
                    cur.execute("SELECT user_id FROM users WHERE username = %s", (username,))
                    user_row = cur.fetchone()
                    
                    if user_row:
                        user_id = user_row[0]
                        cur.execute("""
                            UPDATE patients 
                            SET user_id = %s, is_personal = 1 
                            WHERE patient_id = %s
                        """, (user_id, patient_id))
                        print(f"  ✓ Updated patient {patient_id}: user_id={user_id}, is_personal=1")
                    else:
                        print(f"  ⚠ Warning: Could not find user '{username}' for patient {patient_id}")
            
            db.commit()
            print(f"\n✓ {len(personal_patients)} personal patient records populated")
        else:
            print("  No personal patient records found")
        
        print("\n✅ Migration complete!")
        print("   - user_id column added with foreign key")
        print("   - is_personal flag added")
        print("   - Existing personal patients linked to users")
        print("\nYou can now remove [Personal] prefixes from patient names if desired.")
        
    except pymysql.Error as e:
        db.rollback()
        print(f"✗ Database error: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    print("─" * 70)
    print("Personal Patients Schema Migration")
    print("─" * 70)
    
    try:
        migrate_personal_patients()
    except Exception as e:
        print(f"\n✗ Migration failed: {e}")
        exit(1)
