#!/usr/bin/env python3
"""
Database setup script for MedAlert
This script creates the necessary database and tables
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def setup_database():
    """Create database and tables"""
    
    try:
        # Connect to MySQL without specifying database
        print("🔗 Connecting to MySQL...")
        conn = pymysql.connect(
            host=os.getenv("DB_HOST"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            port=int(os.getenv("DB_PORT")),
            charset='utf8mb4'
        )
        
        cursor = conn.cursor()
        
        # Create database
        db_name = os.getenv("DB_NAME")
        print(f"📦 Creating database '{db_name}'...")
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name}")
        print(f"✓ Database '{db_name}' ready")
        
        # Use database
        cursor.execute(f"USE {db_name}")
        
        # Create users table
        print("📋 Creating users table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(100) UNIQUE NOT NULL,
                email VARCHAR(150) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(50) DEFAULT 'user',
                status VARCHAR(20) DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_username (username),
                INDEX idx_email (email),
                INDEX idx_role (role)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        print("✓ Users table created")
        
        # Create patients table
        print("📋 Creating patients table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS patients (
                patient_id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                age INT NOT NULL,
                gender VARCHAR(10) NOT NULL,
                blood_group VARCHAR(5),
                phone VARCHAR(15),
                address VARCHAR(255),
                status VARCHAR(20),
                doctor VARCHAR(100),
                diagnosis TEXT,
                allergies TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_name (name),
                INDEX idx_status (status)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        print("✓ Patients table created")
        
        # Create medicines table
        print("📋 Creating medicines table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS medicines (
                medicine_id INT AUTO_INCREMENT PRIMARY KEY,
                patient_id INT NOT NULL,
                name VARCHAR(100) NOT NULL,
                dosage VARCHAR(50),
                time time,
                frequency VARCHAR(50),
                stock INT DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
                INDEX idx_patient_id (patient_id),
                INDEX idx_medicine_name (name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        print("✓ Medicines table created")
        
        # Create reminders table
        print("📋 Creating reminders table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                reminder_id INT AUTO_INCREMENT PRIMARY KEY,
                medicine_id INT NOT NULL,
                reminder_time TIME,
                reminder_date DATE,
                is_taken BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
                INDEX idx_medicine_id (medicine_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        print("✓ Reminders table created")
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print("\n✅ Database setup completed successfully!")
        print("You can now run the Flask app with: python backend/app.py")
        
    except Exception as e:
        print(f"\n❌ Error during database setup: {e}")
        print("\nPlease check:")
        print("  1. MySQL/MariaDB is running")
        print("  2. .env file has correct credentials")
        print("  3. Database user has CREATE privileges")
        exit(1)

if __name__ == "__main__":
    setup_database()
