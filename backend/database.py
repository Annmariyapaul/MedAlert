import pymysql
import os
from datetime import date
from dotenv import load_dotenv
import bcrypt

load_dotenv()


# ─────────────────────────────
# CONNECTION
# ─────────────────────────────
def get_connection():
    try:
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
    except Exception as e:
        print(f"✗ DB connection failed: {e}")
        raise


# ─────────────────────────────
# AUTHENTICATION
# ─────────────────────────────
def hash_password(password):
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')


def verify_password(password, password_hash):
    """Verify a password against its hash."""
    return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))


def register_user(username, email, password, role="user"):
    """Register a new user with hashed password and auto-create personal patient record."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Check if username or email already exists
        cur.execute("SELECT user_id FROM users WHERE username = %s OR email = %s", (username, email))
        if cur.fetchone():
            raise ValueError("Username or email already exists")
        
        # Hash password and insert user
        password_hash = hash_password(password)
        cur.execute("""
            INSERT INTO users (username, email, password_hash, role, status)
            VALUES (%s, %s, %s, %s, 'active')
        """, (username, email, password_hash, role))
        
        db.commit()
        user_id = cur.lastrowid
        print(f"✓ User registered: ID={user_id}, username={username}")
        
        # Auto-create personal patient record for new user
        try:
            get_or_create_personal_patient(user_id, username)
        except Exception as e:
            print(f"Warning: Could not create personal patient for {username}: {e}")
        
        return user_id
    except pymysql.Error as e:
        db.rollback()
        raise Exception(f"Database error: {e.args[1] if len(e.args) > 1 else str(e)}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def authenticate_user(username, password):
    """Authenticate user by username and password. Returns user dict if successful."""
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute(
            "SELECT user_id, username, email, role, status FROM users WHERE username = %s",
            (username,)
        )
        user = cur.fetchone()
        
        if not user:
            return None
        
        # Get password hash from a separate query to avoid returning it
        cur.execute("SELECT password_hash FROM users WHERE user_id = %s", (user['user_id'],))
        pwd_row = cur.fetchone()
        
        if not pwd_row or not verify_password(password, pwd_row['password_hash']):
            return None
        
        return user
    finally:
        db.close()


def get_user_by_username(username):
    """Get user by username (for checking existence, etc.)."""
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute(
            "SELECT user_id, username, email, role, status FROM users WHERE username = %s",
            (username,)
        )
        return cur.fetchone()
    finally:
        db.close()


def get_user_by_id(user_id):
    """Get user by ID."""
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute(
            "SELECT user_id, username, email, role, status FROM users WHERE user_id = %s",
            (user_id,)
        )
        return cur.fetchone()
    finally:
        db.close()


def get_user_personal_patient_id(user_id, username):
    """Get or create personal patient ID for a user."""
    db = get_connection()
    try:
        cur = db.cursor()
        # Check if personal patient already exists for this user
        cur.execute("SELECT patient_id FROM patients WHERE name = %s", (f"[Personal] {username}",))
        result = cur.fetchone()
        
        if result:
            return result["patient_id"]
        
        # Create personal patient record
        cur.execute("""
            INSERT INTO patients (name, age, gender, blood_group)
            VALUES (%s, %s, %s, %s)
        """, (f"[Personal] {username}", 0, "N/A", "N/A"))
        db.commit()
        patient_id = cur.lastrowid
        print(f"✓ Personal patient created for user {username}: ID={patient_id}")
        return patient_id
    finally:
        db.close()


# ─────────────────────────────
# DASHBOARD
# ─────────────────────────────
def get_dashboard_data():
    db = get_connection()
    try:
        cur = db.cursor()

        # Exclude personal patient records (those starting with "[Personal]")
        cur.execute("SELECT COUNT(*) AS c FROM patients WHERE name NOT LIKE %s", ('[Personal]%',))
        total_patients = cur.fetchone()["c"]

        cur.execute("SELECT COUNT(*) AS c FROM medicines WHERE patient_id IN (SELECT patient_id FROM patients WHERE name NOT LIKE %s)", ('[Personal]%',))
        total_medicines = cur.fetchone()["c"]

        today = date.today().isoformat()
        # Join reminders through medicines to patient
        cur.execute("""
            SELECT COUNT(*) AS c FROM reminders r 
            JOIN medicines m ON r.medicine_id = m.medicine_id 
            WHERE r.reminder_date = %s 
            AND m.patient_id IN (SELECT patient_id FROM patients WHERE name NOT LIKE %s)
        """, (today, '[Personal]%'))
        total_reminders = cur.fetchone()["c"]

        cur.execute("SELECT COUNT(*) AS c FROM medicines WHERE stock <= 5 AND patient_id IN (SELECT patient_id FROM patients WHERE name NOT LIKE %s)", ('[Personal]%',))
        low_stock = cur.fetchone()["c"]

        # Adherence rate: taken / total for today
        cur.execute("""
            SELECT COUNT(*) AS taken FROM reminders r
            JOIN medicines m ON r.medicine_id = m.medicine_id
            WHERE r.reminder_date = %s AND r.is_taken = 1 
            AND m.patient_id IN (SELECT patient_id FROM patients WHERE name NOT LIKE %s)
        """, (today, '[Personal]%'))
        taken = cur.fetchone()["taken"]
        adherence_rate = round((taken / total_reminders * 100) if total_reminders else 0)

        return {
            "patients":       total_patients,
            "medicines":      total_medicines,
            "reminders":      total_reminders,
            "low_stock":      low_stock,
            "adherence_rate": adherence_rate
        }
    finally:
        db.close()


# ─────────────────────────────
# PATIENTS
# ─────────────────────────────
def add_patient(data):
    db = get_connection()
    try:
        cur = db.cursor()
        if not data.get("name"):  raise ValueError("Patient name is required")
        if not data.get("age"):   raise ValueError("Age is required")
        if not data.get("gender"):raise ValueError("Gender is required")

        age = int(data.get("age", 0))
        cur.execute("""
            INSERT INTO patients
              (name, age, gender, blood_group, phone, address, doctor, diagnosis, allergies, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            str(data.get("name", "")).strip(),
            age,
            str(data.get("gender", "")).strip(),
            str(data.get("blood", "")).strip(),
            str(data.get("phone", "")).strip(),
            str(data.get("address", "")).strip(),
            str(data.get("doctor", "")).strip(),
            str(data.get("diagnosis", "")).strip(),
            str(data.get("allergies", "")).strip(),
        ))
        db.commit()
        patient_id = cur.lastrowid
        print(f"✓ Patient added: ID={patient_id}")
        return patient_id
    except pymysql.Error as e:
        db.rollback()
        raise Exception(f"Database error: {e.args[1] if len(e.args) > 1 else str(e)}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_all_patients(limit=None):
    db = get_connection()
    try:
        cur = db.cursor()
        sql = """
            SELECT p.*,
                   (SELECT COUNT(*) FROM medicines m WHERE m.patient_id = p.patient_id) AS medicine_count
            FROM patients p
            WHERE p.name NOT LIKE %s
            ORDER BY p.patient_id DESC
        """
        params = ('[Personal]%',)
        if limit:
            sql += f" LIMIT {int(limit)}"
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        db.close()


def get_patient_by_id(patient_id):
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
        return cur.fetchone()
    finally:
        db.close()


def get_or_create_personal_patient(user_id, username):
    """Get or create a special 'Personal' patient record for a user's own medicines."""
    db = get_connection()
    try:
        cur = db.cursor()
        # Check if personal patient already exists for this user
        cur.execute("SELECT patient_id FROM patients WHERE name = %s", (f"[Personal] {username}",))
        result = cur.fetchone()
        
        if result:
            return result["patient_id"]
        
        # Create personal patient record
        cur.execute("""
            INSERT INTO patients (name, age, gender, blood_group)
            VALUES (%s, %s, %s, %s)
        """, (f"[Personal] {username}", 0, "N/A", "N/A"))
        db.commit()
        patient_id = cur.lastrowid
        print(f"✓ Personal patient created for user {username}: ID={patient_id}")
        return patient_id
    finally:
        db.close()


def delete_patient(patient_id):
    """Deletes patient + all related medicines and reminders.
    Prevents deletion of [Personal] patient records.
    Manually deletes in correct order: reminders -> medicines -> patient"""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Fetch patient to verify it exists and is not a personal patient
        cur.execute("SELECT name FROM patients WHERE patient_id = %s", (patient_id,))
        patient = cur.fetchone()
        
        if not patient:
            raise ValueError(f"Patient with ID {patient_id} not found")
        
        # Prevent deletion of personal patient records
        if patient.get('name', '').startswith('[Personal]'):
            raise ValueError("Cannot delete personal patient record")
        
        # Delete in correct order to respect foreign key constraints
        # 1. Delete reminders that reference medicines for this patient
        cur.execute("""
            DELETE FROM reminders 
            WHERE medicine_id IN (
                SELECT medicine_id FROM medicines WHERE patient_id = %s
            )
        """, (patient_id,))
        
        # 2. Delete medicines for this patient
        cur.execute("DELETE FROM medicines WHERE patient_id = %s", (patient_id,))
        
        # 3. Delete the patient
        cur.execute("DELETE FROM patients WHERE patient_id = %s", (patient_id,))
        
        db.commit()
        print(f"✓ Patient deleted: ID={patient_id}, Name={patient.get('name')}")
    except pymysql.Error as e:
        db.rollback()
        raise Exception(f"Database error: {e.args[1] if len(e.args) > 1 else str(e)}")
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()


# ─────────────────────────────
# MEDICINES
# ─────────────────────────────
def add_medicine(data):
    """Insert one medicine and auto-generate a reminder for it."""
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("""
            INSERT INTO medicines (patient_id, name, dosage, time, frequency, stock)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            data["patient_id"],
            data["name"],
            data.get("dosage",    ""),
            data.get("time",      ""),
            data.get("frequency", ""),
            int(data.get("stock", 0)),
        ))
        med_id = cur.lastrowid

        # Auto-create today's reminder for this medicine
        if data.get("time"):
            today = date.today().isoformat()
            cur.execute("""
                INSERT INTO reminders (medicine_id, reminder_time, reminder_date, is_taken)
                VALUES (%s, %s, %s, 0)
            """, (med_id, data["time"], today))

        db.commit()
        print(f"✓ Medicine added: ID={med_id}")
        return med_id
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_medicines(patient_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        if patient_id:
            cur.execute("""
                SELECT m.medicine_id, m.patient_id, m.name, m.dosage, 
                       TIME_FORMAT(m.time, '%%H:%%i') AS time, 
                       m.frequency, m.stock, p.name AS patient_name
                FROM medicines m
                JOIN patients p ON p.patient_id = m.patient_id
                WHERE m.patient_id = %s
                ORDER BY m.time ASC
            """, (patient_id,))
        else:
            cur.execute("""
                SELECT m.medicine_id, m.patient_id, m.name, m.dosage, 
                       TIME_FORMAT(m.time, '%%H:%%i') AS time, 
                       m.frequency, m.stock, p.name AS patient_name
                FROM medicines m
                JOIN patients p ON p.patient_id = m.patient_id
                ORDER BY m.medicine_id DESC
            """)
        return cur.fetchall()
    finally:
        db.close()


def delete_medicine(med_id):
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("DELETE FROM medicines WHERE medicine_id = %s", (med_id,))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def update_medicine_stock(med_id, stock):
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("UPDATE medicines SET stock = %s WHERE medicine_id = %s", (stock, med_id))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_low_stock_medicines(threshold=4):
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("""
            SELECT m.medicine_id, m.name, m.stock, m.dosage, p.name AS patient_name
            FROM medicines m
            JOIN patients p ON p.patient_id = m.patient_id
            WHERE m.stock <= %s
            ORDER BY m.stock ASC
        """, (threshold,))
        return cur.fetchall()
    finally:
        db.close()


# ─────────────────────────────
# REMINDERS
# ─────────────────────────────
def get_todays_reminders():
    db = get_connection()
    try:
        cur = db.cursor()
        today = date.today().isoformat()
        cur.execute("""
            SELECT
                r.reminder_id,
                r.is_taken,
                TIME_FORMAT(r.reminder_time, '%%H:%%i') AS time,
                m.name     AS medicine_name,
                m.dosage,
                m.frequency,
                p.name     AS patient_name,
                p.patient_id
            FROM reminders r
            JOIN medicines m ON m.medicine_id = r.medicine_id
            JOIN patients  p ON p.patient_id  = m.patient_id
            WHERE r.reminder_date = %s
            ORDER BY r.reminder_time ASC
        """, (today,))
        return cur.fetchall()
    finally:
        db.close()


def get_all_reminders(patient_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        if patient_id:
            cur.execute("""
                SELECT r.*, m.name AS medicine_name, m.dosage, p.name AS patient_name
                FROM reminders r
                JOIN medicines m ON m.medicine_id = r.medicine_id
                JOIN patients  p ON p.patient_id  = m.patient_id
                WHERE p.patient_id = %s
                ORDER BY r.reminder_date DESC, r.reminder_time ASC
            """, (patient_id,))
        else:
            cur.execute("""
                SELECT r.*, m.name AS medicine_name, m.dosage, p.name AS patient_name
                FROM reminders r
                JOIN medicines m ON m.medicine_id = r.medicine_id
                JOIN patients  p ON p.patient_id  = m.patient_id
                ORDER BY r.reminder_date DESC, r.reminder_time ASC
                LIMIT 100
            """)
        return cur.fetchall()
    finally:
        db.close()


def mark_reminder_taken(reminder_id):
    """Mark reminder as taken and decrease medicine stock by 1."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Get the medicine_id from the reminder
        cur.execute("SELECT medicine_id FROM reminders WHERE reminder_id = %s", (reminder_id,))
        result = cur.fetchone()
        
        if not result:
            raise Exception(f"Reminder {reminder_id} not found")
        
        # Handle both dict and tuple results
        if isinstance(result, dict):
            medicine_id = result.get('medicine_id')
        else:
            medicine_id = result[0]
            
        if not medicine_id:
            raise Exception(f"Medicine ID is null for reminder {reminder_id}")
        
        # Mark reminder as taken
        cur.execute("UPDATE reminders SET is_taken = 1 WHERE reminder_id = %s", (reminder_id,))
        
        # Decrease medicine stock by 1 (minimum 0)
        cur.execute("""
            UPDATE medicines 
            SET stock = IF(stock > 0, stock - 1, 0) 
            WHERE medicine_id = %s
        """, (medicine_id,))
        
        db.commit()
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()


# ─────────────────────────────
# NOTIFICATIONS
# ─────────────────────────────
def get_notifications():
    """Generate smart notifications from DB state."""
    db = get_connection()
    try:
        cur = db.cursor()
        notifications = []

        # 1. Low stock alerts
        cur.execute("""
            SELECT m.name, m.stock, p.name AS patient_name
            FROM medicines m
            JOIN patients p ON p.patient_id = m.patient_id
            WHERE m.stock <= 5
            ORDER BY m.stock ASC
            LIMIT 10
        """)
        for row in cur.fetchall():
            notifications.append({
                "type":    "low_stock",
                "title":   "Low Stock Alert",
                "message": f"{row['name']} for {row['patient_name']} has only {row['stock']} tablet(s) left.",
                "time":    "Just now",
                "read":    False
            })

        # 2. Missed doses (today's reminders not taken, past current time)
        today = date.today().isoformat()
        cur.execute("""
            SELECT m.name AS medicine_name, p.name AS patient_name,
                   TIME_FORMAT(r.reminder_time, '%%H:%%i') AS time
            FROM reminders r
            JOIN medicines m ON m.medicine_id = r.medicine_id
            JOIN patients  p ON p.patient_id  = m.patient_id
            WHERE r.reminder_date = %s AND r.is_taken = 0
              AND r.reminder_time < CURTIME()
            LIMIT 10
        """, (today,))
        for row in cur.fetchall():
            notifications.append({
                "type":    "missed_dose",
                "title":   "Missed Dose",
                "message": f"{row['patient_name']} missed {row['medicine_name']} due at {row['time']}.",
                "time":    "Today",
                "read":    False
            })

        # 3. Taken doses today
        cur.execute("""
            SELECT m.name AS medicine_name, p.name AS patient_name
            FROM reminders r
            JOIN medicines m ON m.medicine_id = r.medicine_id
            JOIN patients  p ON p.patient_id  = m.patient_id
            WHERE r.reminder_date = %s AND r.is_taken = 1
            LIMIT 5
        """, (today,))
        for row in cur.fetchall():
            notifications.append({
                "type":    "success",
                "title":   "Dose Taken",
                "message": f"{row['medicine_name']} taken by {row['patient_name']}.",
                "time":    "Today",
                "read":    True
            })

        return notifications
    finally:
        db.close()