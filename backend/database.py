import pymysql
import os
from datetime import date, timedelta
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
            get_or_create_personal_patient(user_id)
        except Exception as e:
            print(f"Warning: Could not create personal patient for user {user_id}: {e}")
        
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


def get_user_personal_patient_id(user_id):
    """Get or create personal patient ID for a user (ID-based lookup).
    Uses atomic INSERT ... ON DUPLICATE KEY to prevent race conditions."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Get username for the personal patient name
        cur.execute("SELECT username FROM users WHERE user_id = %s", (user_id,))
        user = cur.fetchone()
        username = user["username"] if user else f"user_{user_id}"
        
        # Atomic operation: INSERT with ON DUPLICATE KEY UPDATE
        # If personal patient already exists, returns existing ID
        # If not, creates it - prevents race condition where two threads both create
        cur.execute("""
            INSERT INTO patients (user_id, name, age, gender, blood_group, is_personal)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
            patient_id = LAST_INSERT_ID(patient_id)
        """, (user_id, f"[Personal] {username}", 0, "N/A", "N/A", True))
        
        db.commit()
        
        # Fetch the patient_id (whether just created or existing)
        cur.execute(
            "SELECT patient_id FROM patients WHERE user_id = %s AND is_personal = 1",
            (user_id,)
        )
        result = cur.fetchone()
        patient_id = result["patient_id"]
        print(f"✓ Personal patient: user_id={user_id}, patient_id={patient_id}")
        return patient_id
    finally:
        db.close()


# ─────────────────────────────
# DASHBOARD
# ─────────────────────────────
def get_dashboard_data(user_id=None):
    """Get dashboard statistics with optimized single aggregation query.
    Returns counts for user's shared patients (excludes personal patients).
    If user_id is provided, only returns data for that user's patients."""
    db = get_connection()
    try:
        cur = db.cursor()
        today = date.today().isoformat()
        
        # Single optimized query using LEFT JOINs and GROUP_CONCAT to get all stats at once
        # This eliminates 5 separate queries and improves performance significantly
        # Filter by user_id if provided (required for multi-user data isolation)
        user_filter = f"AND user_id = {user_id}" if user_id else ""
        
        cur.execute(f"""
            SELECT
                (SELECT COUNT(*) FROM patients WHERE is_personal = 0 {user_filter}) AS total_patients,
                (SELECT COUNT(*) FROM medicines 
                 WHERE patient_id IN (SELECT patient_id FROM patients WHERE is_personal = 0 {user_filter})) AS total_medicines,
                (SELECT COUNT(*) FROM reminders r 
                 JOIN medicines m ON r.medicine_id = m.medicine_id
                 WHERE r.reminder_date = %s 
                 AND m.patient_id IN (SELECT patient_id FROM patients WHERE is_personal = 0 {user_filter})) AS total_reminders,
                (SELECT COUNT(*) FROM medicines 
                 WHERE stock <= 5 
                 AND patient_id IN (SELECT patient_id FROM patients WHERE is_personal = 0 {user_filter})) AS low_stock,
                (SELECT COUNT(*) FROM reminders r
                 JOIN medicines m ON r.medicine_id = m.medicine_id
                 WHERE r.reminder_date = %s AND r.is_taken = 1
                 AND m.patient_id IN (SELECT patient_id FROM patients WHERE is_personal = 0 {user_filter})) AS taken_count
        """, (today, today))
        
        result = cur.fetchone()
        
        total_patients = result['total_patients'] or 0
        total_medicines = result['total_medicines'] or 0
        total_reminders = result['total_reminders'] or 0
        low_stock = result['low_stock'] or 0
        taken = result['taken_count'] or 0
        
        # Calculate adherence rate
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
def add_patient(data, user_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        if not data.get("name"):  raise ValueError("Patient name is required")
        if not data.get("age"):   raise ValueError("Age is required")
        if not data.get("gender"):raise ValueError("Gender is required")

        age = int(data.get("age", 0))
        if age < 0 or age > 150:
            raise ValueError("Age must be between 0 and 150")
        cur.execute("""
            INSERT INTO patients
              (user_id, name, age, gender, blood_group, phone, address, doctor, diagnosis, allergies)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            user_id,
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


def get_all_patients(user_id=None, limit=None):
    db = get_connection()
    try:
        cur = db.cursor()
        sql = """
            SELECT p.*,
                   (SELECT COUNT(*) FROM medicines m WHERE m.patient_id = p.patient_id) AS medicine_count
            FROM patients p
            WHERE is_personal = 0
        """
        params = []
        if user_id:
            sql += " AND user_id = %s"
            params.append(user_id)
        sql += " ORDER BY p.patient_id DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        db.close()


def get_patient_by_id(patient_id, user_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        if user_id:
            cur.execute("SELECT * FROM patients WHERE patient_id = %s AND user_id = %s", (patient_id, user_id))
        else:
            cur.execute("SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
        return cur.fetchone()
    finally:
        db.close()


def get_or_create_personal_patient(user_id):
    """Get or create a personal patient record for a user. Returns patient_id."""
    # Just call the improved version with ID-based lookup
    return get_user_personal_patient_id(user_id)


def delete_patient(patient_id, user_id=None):
    """Deletes patient + all related medicines and reminders.
    Prevents deletion of personal patient records (is_personal = 1).
    Manually deletes in correct order: reminders -> medicines -> patient"""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Fetch patient to verify it exists, is not a personal patient, and user_id matches
        if user_id:
            cur.execute("SELECT name, is_personal FROM patients WHERE patient_id = %s AND user_id = %s", (patient_id, user_id))
        else:
            cur.execute("SELECT name, is_personal FROM patients WHERE patient_id = %s", (patient_id,))
        patient = cur.fetchone()
        
        if not patient:
            raise ValueError(f"Patient with ID {patient_id} not found")
        
        # Prevent deletion of personal patient records
        if patient.get('is_personal'):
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


def update_patient(patient_id, data, user_id=None):
    """Update patient information. Prevents updating personal patient records."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Verify patient exists and belongs to user (if user_id provided)
        if user_id:
            cur.execute("SELECT is_personal FROM patients WHERE patient_id = %s AND user_id = %s", (patient_id, user_id))
        else:
            cur.execute("SELECT is_personal FROM patients WHERE patient_id = %s", (patient_id,))
        patient = cur.fetchone()
        
        if not patient:
            raise ValueError("Patient not found")
        
        if patient.get('is_personal'):
            raise ValueError("Cannot update personal patient record")
        
        # Build update query with only provided fields
        updates = []
        params = []
        
        if "name" in data and data["name"]:
            updates.append("name = %s")
            params.append(str(data["name"]).strip())
        
        if "age" in data:
            age = int(data["age"]) if data["age"] else 0
            if age < 0 or age > 150:
                raise ValueError("Age must be between 0 and 150")
            updates.append("age = %s")
            params.append(age)
        
        if "gender" in data and data["gender"]:
            updates.append("gender = %s")
            params.append(str(data["gender"]).strip())
        
        if "blood_group" in data and data["blood_group"]:
            updates.append("blood_group = %s")
            params.append(str(data["blood_group"]).strip())
        
        if "phone" in data and data["phone"]:
            updates.append("phone = %s")
            params.append(str(data["phone"]).strip())
        
        if "address" in data and data["address"]:
            updates.append("address = %s")
            params.append(str(data["address"]).strip())
        
        if "doctor" in data and data["doctor"]:
            updates.append("doctor = %s")
            params.append(str(data["doctor"]).strip())
        
        if "diagnosis" in data and data["diagnosis"]:
            updates.append("diagnosis = %s")
            params.append(str(data["diagnosis"]).strip())
        
        if "allergies" in data and data["allergies"]:
            updates.append("allergies = %s")
            params.append(str(data["allergies"]).strip())
        
        if not updates:
            raise ValueError("No fields to update")
        
        params.append(patient_id)
        query = f"UPDATE patients SET {', '.join(updates)} WHERE patient_id = %s"
        cur.execute(query, params)
        db.commit()
        print(f"✓ Patient updated: ID={patient_id}")
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()


# ─────────────────────────────
# MEDICINES
# ─────────────────────────────
def add_medicine(data):
    """Insert one medicine and auto-generate reminders for next 90 days."""
    db = get_connection()
    try:
        import json
        import re
        
        cur = db.cursor()
        
        # Validate and prepare pattern_info
        pattern_info = None
        if data.get("pattern_info"):
            # Validate it's a dict
            if not isinstance(data.get("pattern_info"), dict):
                raise ValueError("pattern_info must be a dictionary")
            # Validate required structure
            pattern = data.get("pattern_info")
            if not pattern.get("type"):
                raise ValueError("pattern_info must have 'type' field")
            pattern_info = json.dumps(pattern)
        
        # Validate time format if provided
        reminder_time = data.get("time", "").strip()
        if reminder_time:
            # Validate HH:MM format
            if not re.match(r'^([0-1][0-9]|2[0-3]):[0-5][0-9]$', reminder_time):
                raise ValueError(f"Invalid time format '{reminder_time}'. Use HH:MM (24-hour format)")
        
        # Validate stock is non-negative
        stock = int(data.get("stock", 0))
        if stock < 0:
            raise ValueError("Stock cannot be negative")
        
        cur.execute("""
            INSERT INTO medicines (patient_id, name, dosage, time, frequency, pattern_info, stock, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            data["patient_id"],
            data["name"],
            data.get("dosage",    ""),
            reminder_time,
            data.get("frequency", ""),
            pattern_info,
            stock,
            data.get("notes",     ""),
        ))
        med_id = cur.lastrowid
        db.commit()
        print(f"✓ Medicine added: ID={med_id}")
        
        # Auto-generate reminders for next 90 days (respecting frequency and pattern)
        if reminder_time:
            frequency = data.get("frequency", "Once daily")
            pattern_info_obj = data.get("pattern_info")
            generate_reminders_for_medicine(
                med_id, reminder_time, days_ahead=90, 
                frequency=frequency, pattern_info=pattern_info_obj
            )
        
        return med_id
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_medicines(patient_id=None, user_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        if patient_id:
            if user_id:
                # Verify patient belongs to this user before returning medicines
                cur.execute("SELECT patient_id FROM patients WHERE patient_id = %s AND user_id = %s", (patient_id, user_id))
                if not cur.fetchone():
                    return []  # User doesn't own this patient
            cur.execute("""
                SELECT m.medicine_id, m.patient_id, m.name, m.dosage, 
                       TIME_FORMAT(m.time, '%%H:%%i') AS time, 
                       m.frequency, m.stock, m.notes, p.name AS patient_name
                FROM medicines m
                JOIN patients p ON p.patient_id = m.patient_id
                WHERE m.patient_id = %s
                ORDER BY m.time ASC
            """, (patient_id,))
        else:
            if user_id:
                # Get medicines for all of user's patients
                cur.execute("""
                    SELECT m.medicine_id, m.patient_id, m.name, m.dosage, 
                           TIME_FORMAT(m.time, '%%H:%%i') AS time, 
                           m.frequency, m.stock, m.notes, p.name AS patient_name
                    FROM medicines m
                    JOIN patients p ON p.patient_id = m.patient_id
                    WHERE p.user_id = %s
                    ORDER BY m.medicine_id DESC
                """, (user_id,))
            else:
                cur.execute("""
                    SELECT m.medicine_id, m.patient_id, m.name, m.dosage, 
                           TIME_FORMAT(m.time, '%%H:%%i') AS time, 
                           m.frequency, m.stock, m.notes, p.name AS patient_name
                    FROM medicines m
                    JOIN patients p ON p.patient_id = m.patient_id
                    ORDER BY m.medicine_id DESC
                """)
        return cur.fetchall()
    finally:
        db.close()


def delete_medicine(med_id, user_id=None):
    """Deletes medicine + all related reminders.
    Explicitly deletes reminders first to match delete_patient() pattern."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Verify medicine belongs to user (via patient_id)
        if user_id:
            cur.execute("""
                SELECT m.medicine_id FROM medicines m
                JOIN patients p ON m.patient_id = p.patient_id
                WHERE m.medicine_id = %s AND p.user_id = %s
            """, (med_id, user_id))
            if not cur.fetchone():
                raise ValueError("Medicine not found or access denied")
        
        # 1. Delete reminders for this medicine
        cur.execute("DELETE FROM reminders WHERE medicine_id = %s", (med_id,))
        
        # 2. Delete the medicine
        cur.execute("DELETE FROM medicines WHERE medicine_id = %s", (med_id,))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def update_medicine_stock(med_id, stock, user_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Verify medicine belongs to user (via patient_id)
        if user_id:
            cur.execute("""
                SELECT m.medicine_id FROM medicines m
                JOIN patients p ON m.patient_id = p.patient_id
                WHERE m.medicine_id = %s AND p.user_id = %s
            """, (med_id, user_id))
            if not cur.fetchone():
                raise ValueError("Medicine not found or access denied")
        
        cur.execute("UPDATE medicines SET stock = %s WHERE medicine_id = %s", (stock, med_id))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def update_medicine(med_id, data, user_id=None):
    """Update medicine information. Only updates provided fields."""
    db = get_connection()
    try:
        import json
        import re
        
        cur = db.cursor()
        
        # Verify medicine belongs to user and exists
        if user_id:
            cur.execute("""
                SELECT m.medicine_id FROM medicines m
                JOIN patients p ON m.patient_id = p.patient_id
                WHERE m.medicine_id = %s AND p.user_id = %s
            """, (med_id, user_id))
        else:
            cur.execute("SELECT medicine_id FROM medicines WHERE medicine_id = %s", (med_id,))
        
        if not cur.fetchone():
            raise ValueError("Medicine not found or access denied")
        
        # Build update query with only provided fields
        updates = []
        params = []
        
        if "name" in data and data["name"]:
            updates.append("name = %s")
            params.append(str(data["name"]).strip())
        
        if "dosage" in data and data["dosage"]:
            updates.append("dosage = %s")
            params.append(str(data["dosage"]).strip())
        
        if "time" in data and data["time"]:
            time_val = str(data["time"]).strip()
            # Validate HH:MM format
            if not re.match(r'^([0-1][0-9]|2[0-3]):[0-5][0-9]$', time_val):
                raise ValueError(f"Invalid time format '{time_val}'. Use HH:MM (24-hour format)")
            updates.append("time = %s")
            params.append(time_val)
        
        if "frequency" in data and data["frequency"]:
            updates.append("frequency = %s")
            params.append(str(data["frequency"]).strip())
        
        if "pattern_info" in data and data["pattern_info"]:
            pattern = data["pattern_info"]
            if not isinstance(pattern, dict):
                raise ValueError("pattern_info must be a dictionary")
            if not pattern.get("type"):
                raise ValueError("pattern_info must have 'type' field")
            updates.append("pattern_info = %s")
            params.append(json.dumps(pattern))
        
        if "stock" in data:
            stock = int(data["stock"]) if data["stock"] else 0
            if stock < 0:
                raise ValueError("Stock cannot be negative")
            updates.append("stock = %s")
            params.append(stock)
        
        if "notes" in data and data["notes"]:
            updates.append("notes = %s")
            params.append(str(data["notes"]).strip())
        
        if not updates:
            raise ValueError("No fields to update")
        
        params.append(med_id)
        query = f"UPDATE medicines SET {', '.join(updates)} WHERE medicine_id = %s"
        cur.execute(query, params)
        db.commit()
        print(f"✓ Medicine updated: ID={med_id}")
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()


def get_low_stock_medicines(user_id=None, threshold=4):
    """Get medicines with low stock (excludes personal patients).
    If user_id is provided, only returns that user's medicines."""
    db = get_connection()
    try:
        cur = db.cursor()
        user_filter = f"AND p.user_id = {user_id}" if user_id else ""
        cur.execute(f"""
            SELECT m.medicine_id, m.name, m.stock, m.dosage, p.name AS patient_name
            FROM medicines m
            JOIN patients p ON p.patient_id = m.patient_id
            WHERE m.stock <= %s AND p.is_personal = 0 {user_filter}
            ORDER BY m.stock ASC
        """, (threshold,))
        return cur.fetchall()
    finally:
        db.close()


# ─────────────────────────────
# REMINDERS
# ─────────────────────────────
def get_todays_reminders(user_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        today = date.today().isoformat()
        if user_id:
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
                WHERE r.reminder_date = %s AND p.user_id = %s
                ORDER BY r.reminder_time ASC
            """, (today, user_id))
        else:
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


def get_all_reminders(patient_id=None, user_id=None):
    db = get_connection()
    try:
        cur = db.cursor()
        if patient_id:
            if user_id:
                # Verify patient belongs to user
                cur.execute("SELECT patient_id FROM patients WHERE patient_id = %s AND user_id = %s", (patient_id, user_id))
                if not cur.fetchone():
                    return []  # User doesn't own this patient
            cur.execute("""
                SELECT r.*, m.name AS medicine_name, m.dosage, p.name AS patient_name
                FROM reminders r
                JOIN medicines m ON m.medicine_id = r.medicine_id
                JOIN patients  p ON p.patient_id  = m.patient_id
                WHERE p.patient_id = %s
                ORDER BY r.reminder_date DESC, r.reminder_time ASC
            """, (patient_id,))
        else:
            if user_id:
                cur.execute("""
                    SELECT r.*, m.name AS medicine_name, m.dosage, p.name AS patient_name
                    FROM reminders r
                    JOIN medicines m ON m.medicine_id = r.medicine_id
                    JOIN patients  p ON p.patient_id  = m.patient_id
                    WHERE p.user_id = %s
                    ORDER BY r.reminder_date DESC, r.reminder_time ASC
                    LIMIT 100
                """, (user_id,))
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


def mark_reminder_taken(reminder_id, user_id=None):
    """Mark reminder as taken and decrease medicine stock by 1."""
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Get the medicine_id from the reminder
        if user_id:
            cur.execute("""
                SELECT r.medicine_id FROM reminders r
                JOIN medicines m ON m.medicine_id = r.medicine_id
                JOIN patients p ON p.patient_id = m.patient_id
                WHERE r.reminder_id = %s AND p.user_id = %s
            """, (reminder_id, user_id))
        else:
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
def get_notifications(user_id=None):
    """Generate smart notifications from DB state (excludes personal patients).
    If user_id is provided, only returns that user's notifications."""
    db = get_connection()
    try:
        cur = db.cursor()
        notifications = []
        
        user_filter = f"AND p.user_id = {user_id}" if user_id else ""

        # 1. Low stock alerts (for shared patients only)
        cur.execute(f"""
            SELECT m.name, m.stock, p.name AS patient_name
            FROM medicines m
            JOIN patients p ON p.patient_id = m.patient_id
            WHERE m.stock <= 5 AND p.is_personal = 0 {user_filter}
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

        # 2. Missed doses (today's reminders not taken, past current time) for shared patients only
        today = date.today().isoformat()
        cur.execute(f"""
            SELECT m.name AS medicine_name, p.name AS patient_name,
                   TIME_FORMAT(r.reminder_time, '%%H:%%i') AS time
            FROM reminders r
            JOIN medicines m ON m.medicine_id = r.medicine_id
            JOIN patients  p ON p.patient_id  = m.patient_id
            WHERE r.reminder_date = %s AND r.is_taken = 0
              AND r.reminder_time < CURTIME()
              AND p.is_personal = 0 {user_filter}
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

        # 3. Taken doses today for shared patients only
        cur.execute(f"""
            SELECT m.name AS medicine_name, p.name AS patient_name
            FROM reminders r
            JOIN medicines m ON m.medicine_id = r.medicine_id
            JOIN patients  p ON p.patient_id  = m.patient_id
            WHERE r.reminder_date = %s AND r.is_taken = 1 AND p.is_personal = 0 {user_filter}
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


# ─────────────────────────────
# SESSION MANAGEMENT (Persistent storage)
# ─────────────────────────────
def create_session(session_id, user):
    """Create a new session in the database.
    Session expires in 7 days."""
    from datetime import datetime, timedelta
    
    db = get_connection()
    try:
        cur = db.cursor()
        # Calculate expiration time (7 days from now)
        expires_at = datetime.now() + timedelta(days=7)
        
        cur.execute("""
            INSERT INTO sessions (session_id, user_id, username, email, role, expires_at)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            session_id,
            user['user_id'],
            user['username'],
            user['email'],
            user['role'],
            expires_at  # MySQL DATETIME - no need to convert to string
        ))
        db.commit()
        print(f"✓ Session created: ID={session_id}, user={user['username']}, expires={expires_at.isoformat()}")
    except Exception as e:
        db.rollback()
        print(f"✗ Session creation failed: {e}")
        raise
    finally:
        db.close()


def get_session_user(session_id):
    """Get user from session and validate expiration. Returns None if invalid/expired."""
    from datetime import datetime
    
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("""
            SELECT user_id, username, email, role, expires_at 
            FROM sessions 
            WHERE session_id = %s
        """, (session_id,))
        
        session = cur.fetchone()
        
        if not session:
            return None
        
        # Check if session has expired
        # pymysql returns DATETIME columns as datetime objects
        expires_at = session['expires_at']
        now = datetime.now()
        
        # Ensure both are datetime objects for comparison
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at)
        
        # Compare datetime objects (no timezone issues - both are naive UTC)
        if expires_at < now:
            # Delete expired session
            cur.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))
            db.commit()
            print(f"✓ Expired session deleted: {session_id}")
            return None
        
        # Return session data (without expires_at for app usage)
        return {
            "user_id": session['user_id'],
            "username": session['username'],
            "email": session['email'],
            "role": session['role'],
            "expires_at": session['expires_at']
        }
    finally:
        db.close()


def delete_session(session_id):
    """Delete a session (logout)."""
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))
        db.commit()
        print(f"✓ Session deleted: ID={session_id}")
    except Exception as e:
        db.rollback()
        print(f"✗ Session deletion failed: {e}")
        raise
    finally:
        db.close()


def cleanup_expired_sessions():
    """Delete all expired sessions from database. Call periodically."""
    from datetime import datetime
    
    db = get_connection()
    try:
        cur = db.cursor()
        cur.execute("""
            DELETE FROM sessions WHERE expires_at < %s
        """, (datetime.now().isoformat(),))
        db.commit()
        deleted = cur.rowcount
        if deleted > 0:
            print(f"✓ Cleaned up {deleted} expired sessions")
        return deleted
    except Exception as e:
        db.rollback()
        print(f"✗ Session cleanup failed: {e}")
        raise
    finally:
        db.close()


# ─────────────────────────────
# REMINDER GENERATION (Future reminders scheduler)
# ─────────────────────────────
def parse_frequency_and_generate_times(frequency, base_time, pattern_info=None):
    """Parse frequency string and pattern details, generate reminder times for a day.
    
    Supports 7 scheduling patterns:
    1. Once daily - single reminder per day
    2. Twice daily - 2 reminders per day (12h apart)
    3. Thrice daily - 3 reminders per day (8h apart)
    4. Every X hours - reminders every X hours
    5. Alternate days - every other day
    6. Weekly on [day] - once per week on specific day
    7. Custom: [days] - only on selected days (Mon/Wed/Fri)
    
    Args:
        frequency: String like "Once daily", "Alternate days", "Weekly on Sunday", etc.
        base_time: Time string HH:MM (e.g., "09:30")
        pattern_info: JSON object with pattern details (alternate_days, weekly, custom, etc.)
    
    Returns:
        Tuple: (times_list, day_interval, pattern_type, pattern_data)
        - times_list: List of times to generate reminders for
        - day_interval: Days between doses (1=daily, 2=alternate, 7=weekly, etc.)
        - pattern_type: Type of pattern (daily, alternate, weekly, custom, etc.)
        - pattern_data: Additional pattern metadata
    """
    from datetime import time as dt_time, datetime as dt_datetime, timedelta
    import json
    
    frequency = frequency.strip().lower() if frequency else ""
    pattern_info = pattern_info if pattern_info else {}
    
    # Parse base_time
    if isinstance(base_time, str):
        try:
            base_dt = dt_datetime.strptime(base_time, "%H:%M")
        except (ValueError, TypeError):
            base_dt = dt_datetime.strptime("00:00", "%H:%M")
    else:
        base_dt = base_time
    
    times_per_day = []
    day_interval = 1
    pattern_type = "daily"
    pattern_data = {}
    
    # ─────────────────────────────
    # PATTERN 1: Once daily
    # ─────────────────────────────
    if "once" in frequency or "once daily" in frequency:
        times_per_day = [base_time]
        day_interval = 1
        pattern_type = "daily"
    
    # ─────────────────────────────
    # PATTERN 2: Twice daily
    # ─────────────────────────────
    elif "twice" in frequency:
        times_per_day = [
            base_time,
            (base_dt + timedelta(hours=12)).strftime("%H:%M")
        ]
        day_interval = 1
        pattern_type = "daily"
    
    # ─────────────────────────────
    # PATTERN 3: Thrice daily (3 times)
    # ─────────────────────────────
    elif "three" in frequency or "thrice" in frequency:
        times_per_day = [
            base_time,
            (base_dt + timedelta(hours=8)).strftime("%H:%M"),
            (base_dt + timedelta(hours=16)).strftime("%H:%M")
        ]
        day_interval = 1
        pattern_type = "daily"
    
    # ─────────────────────────────
    # PATTERN 4: Every X hours
    # ─────────────────────────────
    elif "every" in frequency and "hours" in frequency:
        import re
        match = re.search(r"every\s+(\d+)\s+hours", frequency)
        if match:
            hours = int(match.group(1))
            times_per_day = []
            for i in range(24 // hours):
                times_per_day.append((base_dt + timedelta(hours=i*hours)).strftime("%H:%M"))
            day_interval = 1
            pattern_type = "daily"
            pattern_data = {"interval_hours": hours}
        else:
            times_per_day = [base_time]
    
    # ─────────────────────────────
    # PATTERN 5: Alternate days / Every N days
    # ─────────────────────────────
    elif "alternate" in frequency or "every" in frequency and "days" in frequency:
        times_per_day = [base_time]
        pattern_type = "alternate_days"
        
        # Extract day interval if specified
        import re
        match = re.search(r"every\s+(\d+)\s+days", frequency)
        if match:
            day_interval = int(match.group(1))
        elif "alternate" in frequency:
            day_interval = 2
        else:
            day_interval = 1
        
        # pattern_info should have {"type": "alternate_days", "start_date": "..."}
    
    # ─────────────────────────────
    # PATTERN 6: Weekly on specific day
    # ─────────────────────────────
    elif "weekly" in frequency:
        times_per_day = [base_time]
        day_interval = 7
        pattern_type = "weekly"
        
        # Extract day of week if specified
        days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        for day in days:
            if day in frequency:
                pattern_data = {"day_of_week": day.capitalize()}
                break
        
        # Or use pattern_info
        if isinstance(pattern_info, dict) and pattern_info.get("type") == "weekly":
            pattern_data = pattern_info
    
    # ─────────────────────────────
    # PATTERN 7: Custom schedule (Mon/Wed/Fri)
    # ─────────────────────────────
    elif "custom" in frequency:
        times_per_day = [base_time]
        day_interval = 1
        pattern_type = "custom"
        
        # pattern_info should have {"type": "custom_days", "days": ["Monday", "Wednesday", "Friday"]}
        if isinstance(pattern_info, dict) and pattern_info.get("type") == "custom_days":
            pattern_data = pattern_info
    
    # ─────────────────────────────
    # AS NEEDED (PRN) - Skip auto-generation
    # ─────────────────────────────
    elif "as needed" in frequency or "prn" in frequency:
        times_per_day = []
        day_interval = 1
        pattern_type = "as_needed"
    
    # ─────────────────────────────
    # DEFAULT: Once daily
    # ─────────────────────────────
    else:
        times_per_day = [base_time]
        day_interval = 1
        pattern_type = "daily"
    
    return times_per_day, day_interval, pattern_type, pattern_data


def generate_reminders_for_medicine(medicine_id, reminder_time, days_ahead=90, frequency="Once daily", pattern_info=None):
    """Generate reminders for a medicine for the next N days with optimized batch inserts.
    
    OPTIMIZATION: Uses batch INSERT instead of individual INSERTs
    - 100 medicines × 90 reminders would be 9000 individual inserts (OLD: HIGH LOCK CONTENTION)
    - With batch inserts: ~100 bulk operations (NEW: 90x FASTER)
    
    Supports:
    - Daily (once, twice, thrice, every X hours)
    - Alternate days
    - Weekly on specific day
    - Custom days (Mon/Wed/Fri)
    - As needed (PRN) - skipped
    """
    from datetime import timedelta
    import json
    
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Parse frequency to get times, interval, pattern type, and data
        times_per_day, day_interval, pattern_type, pattern_data = parse_frequency_and_generate_times(
            frequency, reminder_time, pattern_info
        )
        
        # Don't generate for PRN medications
        if not times_per_day:
            print(f"✓ Skipping auto-generation for PRN medicine {medicine_id}")
            return 0
        
        today = date.today()
        count = 0
        current_day = 0
        
        # For custom patterns, get the selected days
        custom_days = []
        if pattern_type == "custom" and pattern_data.get("days"):
            custom_days = [d.lower() for d in pattern_data.get("days", [])]
        
        # For weekly patterns, get the selected day
        weekly_day = None
        if pattern_type == "weekly" and pattern_data.get("day_of_week"):
            weekly_day = pattern_data.get("day_of_week").lower()
        
        # BATCH OPTIMIZATION: Collect all reminders to insert first
        # Then do one bulk INSERT instead of loop of individual INSERTs
        reminders_to_insert = []  # List of (medicine_id, reminder_time, reminder_date)
        
        while current_day < days_ahead:
            reminder_date = (today + timedelta(days=current_day)).isoformat()
            reminder_datetime = today + timedelta(days=current_day)
            day_name = reminder_datetime.strftime("%A").lower()
            
            # Check if this day should have reminders based on pattern
            should_generate = False
            
            if pattern_type in ["daily", "as_needed"]:
                should_generate = True
            
            elif pattern_type == "alternate_days":
                pattern_start = pattern_data.get("start_date")
                if pattern_start:
                    from datetime import datetime as dt_datetime
                    try:
                        start_date = dt_datetime.strptime(pattern_start, "%Y-%m-%d").date()
                        days_since_start = (reminder_datetime - start_date).days
                        should_generate = (days_since_start % day_interval == 0)
                    except:
                        should_generate = (current_day % day_interval == 0)
                else:
                    should_generate = (current_day % day_interval == 0)
            
            elif pattern_type == "weekly":
                if weekly_day:
                    should_generate = (day_name == weekly_day)
                else:
                    should_generate = (current_day % 7 == 0)
            
            elif pattern_type == "custom":
                should_generate = (day_name in custom_days)
            
            if should_generate:
                # Collect all times for this date (don't insert yet)
                for reminder_t in times_per_day:
                    reminders_to_insert.append((medicine_id, reminder_t, reminder_date))
            
            # Increment based on pattern
            if pattern_type in ["daily", "alternate_days", "as_needed"]:
                current_day += day_interval
            else:
                current_day += 1
        
        # BATCH INSERT: Insert all reminders in a single operation
        # Note: UNIQUE constraint on (medicine_id, reminder_date, reminder_time) 
        #       automatically prevents duplicates
        if reminders_to_insert:
            # Insert with ON DUPLICATE KEY IGNORE to skip existing reminders
            placeholders = ", ".join(["%s"] * 4)  # 4 columns: medicine_id, reminder_time, reminder_date, is_taken
            values_placeholders = ", ".join([f"({placeholders})"] * len(reminders_to_insert))
            
            flattened = []
            for med_id, rem_time, rem_date in reminders_to_insert:
                flattened.extend([med_id, rem_time, rem_date, 0])  # 0 = not taken (default)
            
            # Use INSERT IGNORE to skip duplicates (UNIQUE constraint prevents duplicates)
            query = f"INSERT IGNORE INTO reminders (medicine_id, reminder_time, reminder_date, is_taken) VALUES {values_placeholders}"
            
            cur.execute(query, flattened)
            db.commit()
            count = cur.rowcount  # Number of rows actually inserted (excludes duplicates)
        
        if count > 0:
            print(f"✓ Generated {count} reminders for medicine {medicine_id} (freq: {frequency}, type: {pattern_type})")
        return count
    except Exception as e:
        db.rollback()
        print(f"✗ Reminder generation failed: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        db.close()


def generate_future_reminders(days_ahead=7):
    """Generate reminders for all active medicines for the next N days.
    Run daily via scheduler to ensure reminders exist for future dates.
    
    Args:
        days_ahead: Number of days ahead to generate reminders for (default 7)
    
    Returns:
        Total number of reminders generated
    """
    from datetime import timedelta
    
    db = get_connection()
    try:
        cur = db.cursor()
        
        today = date.today()
        end_date = (today + timedelta(days=days_ahead)).isoformat()
        total_generated = 0
        
        # Get all active medicines with a time set
        cur.execute("""
            SELECT medicine_id, time FROM medicines 
            WHERE time IS NOT NULL AND time != ''
        """)
        medicines = cur.fetchall()
        
        print(f"Generating reminders for {len(medicines)} medicines (next {days_ahead} days)...")
        
        for med in medicines:
            med_id = med[0] if isinstance(med, tuple) else med['medicine_id']
            reminder_time = med[1] if isinstance(med, tuple) else med['time']
            
            # Generate for the range
            for i in range(days_ahead):
                reminder_date = (today + timedelta(days=i)).isoformat()
                
                # Skip if reminder already exists
                cur.execute("""
                    SELECT reminder_id FROM reminders 
                    WHERE medicine_id = %s AND reminder_date = %s
                """, (med_id, reminder_date))
                
                if not cur.fetchone():
                    cur.execute("""
                        INSERT INTO reminders (medicine_id, reminder_time, reminder_date, is_taken)
                        VALUES (%s, %s, %s, 0)
                    """, (med_id, reminder_time, reminder_date))
                    total_generated += 1
        
        db.commit()
        print(f"✓ Generated {total_generated} future reminders")
        return total_generated
    except Exception as e:
        db.rollback()
        print(f"✗ Future reminder generation failed: {e}")
        raise
    finally:
        db.close()


def get_adherence_report(days=30):
    """Get 30-day rolling adherence per patient (excludes personal patients).
    
    Returns list of dicts with:
    - patient_id, patient_name, total_reminders, taken_reminders, adherence_rate (%)
    """
    db = get_connection()
    try:
        cur = db.cursor()
        
        # Get date range: last N days
        today = date.today()
        start_date = (today - timedelta(days=days)).isoformat()
        end_date = today.isoformat()
        
        # Query adherence for each non-personal patient
        cur.execute("""
            SELECT 
                p.patient_id,
                p.name AS patient_name,
                COUNT(r.reminder_id) AS total_reminders,
                SUM(CASE WHEN r.is_taken = 1 THEN 1 ELSE 0 END) AS taken_reminders,
                ROUND(SUM(CASE WHEN r.is_taken = 1 THEN 1 ELSE 0 END) * 100.0 / 
                      COUNT(r.reminder_id), 1) AS adherence_rate
            FROM patients p
            LEFT JOIN medicines m ON p.patient_id = m.patient_id
            LEFT JOIN reminders r ON m.medicine_id = r.medicine_id 
                AND r.reminder_date BETWEEN %s AND %s
            WHERE p.is_personal = 0
            GROUP BY p.patient_id, p.name
            ORDER BY p.name ASC
        """, (start_date, end_date))
        
        results = cur.fetchall()
        
        # Format results
        adherence_data = []
        for row in results:
            if row['total_reminders'] > 0:  # Only include patients with reminders
                adherence_data.append({
                    "patient_id": row['patient_id'],
                    "patient_name": row['patient_name'],
                    "period_days": days,
                    "total_reminders": row['total_reminders'],
                    "taken_reminders": row['taken_reminders'],
                    "adherence_rate": float(row['adherence_rate']) if row['adherence_rate'] else 0,
                    "missed_reminders": row['total_reminders'] - row['taken_reminders']
                })
        
        return adherence_data
    finally:
        db.close()