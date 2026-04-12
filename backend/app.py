from flask import Flask, request, send_from_directory, jsonify, make_response
from flask_cors import CORS
from database import (
    get_connection, add_patient,
    get_all_patients, get_patient_by_id, delete_patient, update_patient,
    get_medicines, add_medicine, delete_medicine, update_medicine_stock, update_medicine,
    get_low_stock_medicines,
    get_todays_reminders, mark_reminder_taken, get_all_reminders,
    get_notifications, get_dashboard_data,
    register_user, authenticate_user, get_user_by_username, get_user_by_id,
    get_user_personal_patient_id,
    create_session, get_session_user, delete_session, cleanup_expired_sessions,
    generate_future_reminders, generate_reminders_for_medicine, get_adherence_report,
    parse_frequency_and_generate_times
)
from dotenv import load_dotenv
from functools import wraps
import os
import uuid
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler

load_dotenv()

app = Flask(
    __name__,
    static_folder="../frontend",
    static_url_path=""
)

app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', os.urandom(32).hex())

# Security: Use secure cookies in production (HTTPS only)
# Set SECURE_COOKIES=true in production environment
SECURE_COOKIES = os.getenv('SECURE_COOKIES', 'false').lower() == 'true'

allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:5000").split(",")

CORS(app,
    resources={
        r"/*": {
            "origins": allowed_origins,
            "methods": ["GET", "POST", "DELETE", "PUT", "OPTIONS"],
            "allow_headers": ["Content-Type"],
            "supports_credentials": True
        }
    }
)

# ─────────────────────────────
# BACKGROUND SCHEDULER (APScheduler)
# ─────────────────────────────
# Uses APScheduler for robust job scheduling with better reliability than threading

from threading import Thread
import time

def cleanup_sessions_periodically():
    """Background task: clean up expired sessions every hour."""
    while True:
        try:
            time.sleep(3600)  # Run every hour
            cleanup_expired_sessions()
        except Exception as e:
            print(f"✗ Session cleanup error: {e}")


def generate_next_day_reminders():
    """Scheduled job: Generate reminders for the next day at 2 AM daily.
    Ensures all active medicines have reminders for tomorrow, respecting frequency."""
    try:
        db = get_connection()
        cur = db.cursor()
        
        # Get all active medicines with a time set
        cur.execute("""
            SELECT m.medicine_id, m.time, m.frequency
            FROM medicines m
            JOIN patients p ON m.patient_id = p.patient_id
            WHERE m.time IS NOT NULL 
            AND TIME(m.time) != '00:00:00'
            AND p.status = 'active'
        """)
        
        medicines = cur.fetchall()
        db.close()
        
        tomorrow = (datetime.now() + timedelta(days=1)).date()
        count = 0
        skipped = 0
        
        for med in medicines:
            frequency = med.get('frequency', 'Once daily')
            times_per_day, day_interval = parse_frequency_and_generate_times(frequency, med['time'])
            
            # Skip PRN medications
            if not times_per_day:
                skipped += 1
                continue
            
            # For non-daily frequencies (like weekly), only generate if it's the right day
            if day_interval > 1:
                # Get the medicine's original creation date from oldest reminder
                db = get_connection()
                cur = db.cursor()
                cur.execute("""
                    SELECT MIN(reminder_date) as first_date 
                    FROM reminders 
                    WHERE medicine_id = %s
                """, (med['medicine_id'],))
                result = cur.fetchone()
                db.close()
                
                if result and result.get('first_date'):
                    first_date = result['first_date']
                    # Calculate days since first reminder
                    if isinstance(first_date, str):
                        from datetime import datetime as dt_datetime
                        first_date = dt_datetime.strptime(first_date, '%Y-%m-%d').date()
                    
                    days_since_first = (tomorrow - first_date).days
                    
                    # Only generate if it's a multiple of day_interval
                    if days_since_first % day_interval != 0:
                        continue
            
            # Generate all times for tomorrow
            db = get_connection()
            cur = db.cursor()
            
            for reminder_time in times_per_day:
                # Check if reminder already exists for tomorrow at this time
                cur.execute(
                    """SELECT reminder_id FROM reminders 
                       WHERE medicine_id = %s AND DATE(reminder_date) = %s AND reminder_time = %s""",
                    (med['medicine_id'], tomorrow, reminder_time)
                )
                
                if not cur.fetchone():
                    # Insert reminder for tomorrow
                    cur.execute(
                        """INSERT INTO reminders (medicine_id, reminder_time, reminder_date, is_taken) 
                           VALUES (%s, %s, %s, 0)""",
                        (med['medicine_id'], reminder_time, tomorrow)
                    )
                    db.commit()
                    count += 1
            
            db.close()
        
        msg = f"✓ Daily reminder job: {count} reminders generated for tomorrow"
        if skipped > 0:
            msg += f", {skipped} PRN medicines skipped"
        print(msg)
        
    except Exception as e:
        print(f"✗ Daily reminder generation error: {e}")
        import traceback
        traceback.print_exc()


def generate_future_reminders_periodically():
    """Background task: generate future reminders every 12 hours.
    Ensures reminders exist for upcoming days even if medicines were added long ago."""
    while True:
        try:
            time.sleep(43200)  # Run every 12 hours
            generate_future_reminders(days_ahead=7)
        except Exception as e:
            print(f"✗ Future reminder generation error: {e}")


# Initialize APScheduler
scheduler = BackgroundScheduler()

# Add scheduled jobs
scheduler.add_job(
    func=generate_next_day_reminders,
    trigger="cron",
    hour=2,
    minute=0,
    name="daily_reminder_generation",
    replace_existing=True
)
print("✓ Scheduled: Daily reminder generation at 2:00 AM")

# Start the scheduler
scheduler.start()

# Start legacy background threads (daemon so they don't block shutdown)
cleanup_thread = Thread(target=cleanup_sessions_periodically, daemon=True)
cleanup_thread.start()
print("✓ Session cleanup scheduler started (runs every hour)")

reminder_thread = Thread(target=generate_future_reminders_periodically, daemon=True)
reminder_thread.start()
print("✓ Future reminder scheduler started (runs every 12 hours)")


# ─────────────────────────────
# SESSION MANAGEMENT (Persistent database storage - survives restarts)
# ─────────────────────────────
# Sessions are now stored in MySQL database (see: database.py)
# This fixes the critical bug where all users were silently logged out on Flask restart



def require_auth(f):
    """Decorator to require authentication."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        session_id = request.cookies.get('session_id')
        if not session_id:
            return jsonify({"status": "error", "message": "Unauthorized - no session"}), 401
        
        user = get_session_user(session_id)
        if not user:
            return jsonify({"status": "error", "message": "Unauthorized - invalid session"}), 401
        
        request.current_user = user
        return f(*args, **kwargs)
    
    return decorated_function

# ─────────────────────────────
# SERVE STATIC PAGES
# ─────────────────────────────
@app.route("/")
def index():
    return send_from_directory("../frontend", "login.html")

@app.route("/dashboard")
def dashboard_page():
    return send_from_directory("../frontend", "dashboard.html")


# ─────────────────────────────
# AUTH
# ─────────────────────────────
@app.route("/register", methods=["POST"])
def register():
    """Register a new user."""
    try:
        data = request.get_json()
        username = (data.get("username") or "").strip()
        email = (data.get("email") or "").strip()
        password = (data.get("password") or "").strip()
        
        # Validation
        if not username or len(username) < 3:
            return jsonify({"status": "error", "message": "Username must be at least 3 characters"}), 400
        if not email or "@" not in email:
            return jsonify({"status": "error", "message": "Invalid email address"}), 400
        if not password or len(password) < 6:
            return jsonify({"status": "error", "message": "Password must be at least 6 characters"}), 400
        
        # Check if user exists
        if get_user_by_username(username):
            return jsonify({"status": "error", "message": "Username already exists"}), 400
        
        # Register user
        user_id = register_user(username, email, password, role="user")
        return jsonify({
            "status": "success",
            "message": "User registered successfully",
            "user_id": user_id
        }), 201
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        print(f"❌ /register error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/login", methods=["POST"])
def login():
    """Login user with username and password - sets secure HTTP-only cookie."""
    try:
        data = request.get_json()
        username = (data.get("username") or "").strip()
        password = (data.get("password") or "").strip()

        if not username or not password:
            return jsonify({"status": "error", "message": "Username and password required"}), 400

        # Authenticate user
        user = authenticate_user(username, password)
        
        if user:
            # Create session in database
            session_id = str(uuid.uuid4())
            create_session(session_id, user)
            
            # Create response with secure HTTP-only cookie
            response = make_response(jsonify({
                "status": "success",
                "message": "Login successful"
            }))
            
            response.set_cookie(
                'session_id',
                session_id,
                httponly=True,           # ✓ Prevents XSS attacks
                secure=SECURE_COOKIES,   # True in production (HTTPS only), False in development
                samesite='Lax',          # ✓ CSRF protection
                max_age=7*24*60*60       # 7 days
            )
            
            return response
        else:
            return jsonify({"status": "error", "message": "Invalid username or password"}), 401
    except Exception as e:
        print(f"❌ /login error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/logout", methods=["POST"])
def logout():
    """Logout user - delete session from database."""
    try:
        session_id = request.cookies.get('session_id')
        if session_id:
            delete_session(session_id)
        
        response = make_response(jsonify({"status": "success", "message": "Logged out successfully"}))
        response.set_cookie('session_id', '', max_age=0)  # Clear cookie
        return response
    except Exception as e:
        print(f"❌ /logout error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/me", methods=["GET"])
@require_auth
def get_current_user():
    """Get current authenticated user info."""
    return jsonify({
        "status": "success",
        "user": request.current_user
    })


# ─────────────────────────────
# DASHBOARD
# ─────────────────────────────
@app.route("/dashboard-data")
@require_auth
def dashboard_data():
    try:
        user_id = request.current_user["user_id"]
        data = get_dashboard_data(user_id=user_id)
        return jsonify(data)
    except Exception as e:
        print(f"❌ /dashboard-data error: {e}")
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────
# PATIENTS
# ─────────────────────────────
@app.route("/patients", methods=["GET"])
@require_auth
def patients_list():
    try:
        user_id = request.current_user["user_id"]
        limit = request.args.get("limit", None)
        patients = get_all_patients(user_id=user_id, limit=int(limit) if limit else None)
        return jsonify({"status": "success", "patients": patients})
    except Exception as e:
        print(f"❌ /patients error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/patients/<int:patient_id>", methods=["GET"])
@require_auth
def patient_detail(patient_id):
    try:
        user_id = request.current_user["user_id"]
        patient = get_patient_by_id(patient_id, user_id=user_id)
        if not patient:
            return jsonify({"status": "error", "message": "Patient not found"}), 404
        return jsonify({"status": "success", "patient": patient})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/patient", methods=["POST"])
@require_auth
def add_patient_route():
    try:
        user_id = request.current_user["user_id"]
        data = {
            "name":      request.form.get("patientName", "").strip(),
            "age":       request.form.get("age",         "").strip(),
            "gender":    request.form.get("gender",      "").strip(),
            "blood":     request.form.get("bloodGroup",  "").strip(),
            "phone":     request.form.get("phone",       "").strip(),
            "address":   request.form.get("address",     "").strip(),
            "doctor":    request.form.get("doctor",      "").strip(),
            "diagnosis": request.form.get("diagnosis",   "").strip(),
            "allergies": request.form.get("allergies",   "").strip(),
        }

        if not data["name"]:
            return jsonify({"status": "error", "message": "Patient name is required"}), 400
        if not data["age"]:
            return jsonify({"status": "error", "message": "Age is required"}), 400
        if not data["gender"]:
            return jsonify({"status": "error", "message": "Gender is required"}), 400

        patient_id = add_patient(data, user_id=user_id)
        return jsonify({"status": "success", "patient_id": patient_id, "message": "Patient added successfully"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/patient/<int:patient_id>", methods=["DELETE"])
@require_auth
def delete_patient_route(patient_id):
    try:
        user_id = request.current_user["user_id"]
        delete_patient(patient_id, user_id=user_id)
        return jsonify({"status": "success", "message": "Patient deleted"})
    except ValueError as e:
        # Validation errors (patient not found, personal patient, etc.)
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        # Server errors
        print(f"❌ /patient/{patient_id} DELETE error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/patient/<int:patient_id>", methods=["PUT"])
@require_auth
def update_patient_route(patient_id):
    """Update patient information. Only provided fields are updated."""
    try:
        user_id = request.current_user["user_id"]
        data = {
            "name":      request.form.get("patientName", "").strip() if request.form.get("patientName") else None,
            "age":       request.form.get("age", "").strip() if request.form.get("age") else None,
            "gender":    request.form.get("gender", "").strip() if request.form.get("gender") else None,
            "blood_group": request.form.get("bloodGroup", "").strip() if request.form.get("bloodGroup") else None,
            "phone":     request.form.get("phone", "").strip() if request.form.get("phone") else None,
            "address":   request.form.get("address", "").strip() if request.form.get("address") else None,
            "doctor":    request.form.get("doctor", "").strip() if request.form.get("doctor") else None,
            "diagnosis": request.form.get("diagnosis", "").strip() if request.form.get("diagnosis") else None,
            "allergies": request.form.get("allergies", "").strip() if request.form.get("allergies") else None,
        }
        
        # Remove None values (field not provided)
        data = {k: v for k, v in data.items() if v is not None}
        
        if not data:
            return jsonify({"status": "error", "message": "No fields to update"}), 400
        
        update_patient(patient_id, data, user_id=user_id)
        return jsonify({"status": "success", "message": "Patient updated successfully"})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        print(f"❌ /patient/{patient_id} PUT error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# MEDICINES
# ─────────────────────────────
@app.route("/medicines", methods=["GET"])
@require_auth
def medicines_list():
    try:
        user_id = request.current_user["user_id"]
        patient_id = request.args.get("patient_id")
        meds = get_medicines(patient_id=int(patient_id) if patient_id else None, user_id=user_id)
        return jsonify({"status": "success", "medicines": meds})
    except Exception as e:
        print(f"❌ /medicines error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines", methods=["POST"])
@require_auth
def add_medicine_route():
    try:
        patient_id  = request.form.get("patient_id")
        med_names   = request.form.getlist("medName")
        dosages     = request.form.getlist("dosage")
        times       = request.form.getlist("time")
        frequencies = request.form.getlist("frequency")
        stocks      = request.form.getlist("stock")
        notes_list  = request.form.getlist("notes")
        pattern_days_list = request.form.getlist("pattern_days")

        if not patient_id:
            return jsonify({"status": "error", "message": "patient_id is required"}), 400

        # Support both single medicine (modal form) and batch
        count = len(med_names)
        if count == 0:
            return jsonify({"status": "error", "message": "No medicine data provided"}), 400

        inserted = []
        for i in range(count):
            med_data = {
                "patient_id": int(patient_id),
                "name":       med_names[i],
                "dosage":     dosages[i]     if i < len(dosages)     else "",
                "time":       times[i]       if i < len(times)       else "",
                "frequency":  frequencies[i] if i < len(frequencies) else "",
                "stock":      int(stocks[i]) if i < len(stocks) and stocks[i] else 0,
                "notes":      notes_list[i]  if i < len(notes_list)  else "",
            }
            
            # Handle pattern_info for custom schedules
            frequency = frequencies[i] if i < len(frequencies) else ""
            if frequency == "Custom schedule" and i < len(pattern_days_list) and pattern_days_list[i]:
                days = [d.strip() for d in pattern_days_list[i].split(",")]
                med_data["pattern_info"] = {"type": "custom_days", "days": days}
            
            med_id = add_medicine(med_data)
            inserted.append(med_id)

        return jsonify({"status": "success", "inserted": len(inserted)})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/<int:med_id>", methods=["DELETE"])
@require_auth
def delete_medicine_route(med_id):
    try:
        user_id = request.current_user["user_id"]
        delete_medicine(med_id, user_id=user_id)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/<int:med_id>", methods=["PUT"])
@require_auth
def update_medicine_route(med_id):
    """Update medicine information. Only provided fields are updated."""
    try:
        user_id = request.current_user["user_id"]
        
        # Handle both JSON and form data
        if request.is_json:
            data = request.get_json()
        else:
            data = {
                "name":      request.form.get("medName", "").strip() if request.form.get("medName") else None,
                "dosage":    request.form.get("dosage", "").strip() if request.form.get("dosage") else None,
                "time":      request.form.get("time", "").strip() if request.form.get("time") else None,
                "frequency": request.form.get("frequency", "").strip() if request.form.get("frequency") else None,
                "stock":     request.form.get("stock", "").strip() if request.form.get("stock") else None,
                "notes":     request.form.get("notes", "").strip() if request.form.get("notes") else None,
            }
        
        # Remove None values (field not provided)
        data = {k: v for k, v in data.items() if v is not None}
        
        if not data:
            return jsonify({"status": "error", "message": "No fields to update"}), 400
        
        update_medicine(med_id, data, user_id=user_id)
        return jsonify({"status": "success", "message": "Medicine updated successfully"})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        print(f"❌ /medicines/{med_id} PUT error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/<int:med_id>/stock", methods=["POST"])
@require_auth
def update_stock_route(med_id):
    try:
        user_id = request.current_user["user_id"]
        data  = request.get_json()
        stock = data.get("stock")
        if stock is None or stock < 0:
            return jsonify({"status": "error", "message": "Invalid stock value"}), 400
        update_medicine_stock(med_id, stock, user_id=user_id)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/low-stock", methods=["GET"])
@require_auth
def low_stock_route():
    try:
        user_id = request.current_user["user_id"]
        threshold = int(request.args.get("threshold", 5))
        meds = get_low_stock_medicines(user_id=user_id, threshold=threshold)
        return jsonify({"status": "success", "medicines": meds})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# PERSONAL MEDICINES (My Medicines)
# ─────────────────────────────
@app.route("/my-medicines", methods=["GET"])
@require_auth
def my_medicines_list():
    """Get current user's personal medicines."""
    try:
        user_id = request.current_user["user_id"]
        # Get or create personal patient record for this user
        personal_patient_id = get_user_personal_patient_id(user_id)
        meds = get_medicines(patient_id=personal_patient_id)
        return jsonify({"status": "success", "medicines": meds})
    except Exception as e:
        print(f"❌ /my-medicines error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/my-medicines", methods=["POST"])
@require_auth
def add_my_medicine():
    """Add medicine to current user's personal medicines."""
    try:
        user_id = request.current_user["user_id"]
        med_name = request.form.get("medName", "").strip()
        dosage = request.form.get("dosage", "").strip()
        time_val = request.form.get("time", "").strip()
        frequency = request.form.get("frequency", "").strip()
        stock = request.form.get("stock", "0").strip()
        
        if not med_name:
            return jsonify({"status": "error", "message": "Medicine name is required"}), 400
        
        # Get or create personal patient record for this user
        personal_patient_id = get_user_personal_patient_id(user_id)
        
        med_id = add_medicine({
            "patient_id": personal_patient_id,
            "name": med_name,
            "dosage": dosage,
            "time": time_val if time_val else None,
            "frequency": frequency,
            "stock": int(stock) if stock else 0
        })
        
        return jsonify({"status": "success", "medicine_id": med_id})
    except Exception as e:
        print(f"❌ /my-medicines POST error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/my-medicines/<int:med_id>", methods=["DELETE"])
@require_auth
def delete_my_medicine(med_id):
    """Delete personal medicine."""
    try:
        delete_medicine(med_id)
        return jsonify({"status": "success", "message": "Medicine deleted"})
    except Exception as e:
        print(f"❌ /my-medicines DELETE error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/my-medicines/<int:med_id>/stock", methods=["POST"])
@require_auth
def update_my_medicine_stock(med_id):
    """Update personal medicine stock."""
    try:
        data = request.get_json()
        stock = int(data.get("stock", 0))
        update_medicine_stock(med_id, stock)
        return jsonify({"status": "success", "message": "Stock updated"})
    except Exception as e:
        print(f"❌ /my-medicines stock error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# REMINDERS
# ─────────────────────────────
@app.route("/reminders/today", methods=["GET"])
@require_auth
def reminders_today():
    try:
        user_id = request.current_user["user_id"]
        reminders = get_todays_reminders(user_id=user_id)
        return jsonify({"status": "success", "reminders": reminders})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/reminders", methods=["GET"])
@require_auth
def reminders_all():
    try:
        user_id = request.current_user["user_id"]
        patient_id = request.args.get("patient_id")
        reminders  = get_all_reminders(patient_id=int(patient_id) if patient_id else None, user_id=user_id)
        return jsonify({"status": "success", "reminders": reminders})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/reminders/<int:reminder_id>/taken", methods=["POST"])
@require_auth
def mark_taken_route(reminder_id):
    try:
        user_id = request.current_user["user_id"]
        mark_reminder_taken(reminder_id, user_id=user_id)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# NOTIFICATIONS
# ─────────────────────────────
@app.route("/notifications", methods=["GET"])
@require_auth
def notifications_route():
    try:
        user_id = request.current_user["user_id"]
        notifs = get_notifications(user_id=user_id)
        return jsonify({"status": "success", "notifications": notifs})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# ADHERENCE REPORTS
# ─────────────────────────────
@app.route("/adherence/report", methods=["GET"])
@require_auth
def adherence_report_route():
    """Get 30-day rolling adherence report per patient.
    
    Query params:
    - days: Number of days to report (default: 30)
    
    Returns:
    [
        {
            "patient_id": 1,
            "patient_name": "John Doe",
            "period_days": 30,
            "total_reminders": 60,
            "taken_reminders": 54,
            "adherence_rate": 90.0,
            "missed_reminders": 6
        },
        ...
    ]
    """
    try:
        days = int(request.args.get("days", 30))
        
        # Validate days parameter
        if days < 1 or days > 365:
            return jsonify({"status": "error", "message": "days must be between 1 and 365"}), 400
        
        report = get_adherence_report(days=days)
        
        return jsonify({
            "status": "success",
            "period_days": days,
            "report_date": datetime.now().isoformat(),
            "data": report
        })
    except ValueError:
        return jsonify({"status": "error", "message": "days parameter must be an integer"}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# RUN
# ─────────────────────────────
if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    port = int(os.getenv("PORT", 5000))
    app.run(debug=debug_mode, host="0.0.0.0", port=port)