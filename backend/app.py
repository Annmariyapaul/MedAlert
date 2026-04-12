from flask import Flask, request, send_from_directory, jsonify, make_response
from flask_cors import CORS
from database import (
    get_connection, add_patient,
    get_all_patients, get_patient_by_id, delete_patient,
    get_medicines, add_medicine, delete_medicine, update_medicine_stock,
    get_low_stock_medicines,
    get_todays_reminders, mark_reminder_taken, get_all_reminders,
    get_notifications, get_dashboard_data,
    register_user, authenticate_user, get_user_by_username, get_user_by_id,
    get_user_personal_patient_id
)
from dotenv import load_dotenv
from functools import wraps
import os
import uuid
from datetime import datetime, timedelta

load_dotenv()

app = Flask(
    __name__,
    static_folder="../frontend",
    static_url_path=""
)

app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', os.urandom(32).hex())

CORS(app, 
    resources={
        r"/*": {
            "origins": "http://127.0.0.1:5000",  # ✅ exact frontend origin
            "methods": ["GET", "POST", "DELETE", "PUT", "OPTIONS"],
            "allow_headers": ["Content-Type"],
            "supports_credentials": True
        }
    }
)

# ─────────────────────────────
# SESSION MANAGEMENT (In-memory for demo, use Redis/DB for production)
# ─────────────────────────────
ACTIVE_SESSIONS = {}  # session_id -> {user_id, username, email, role, expires_at}


def create_session(user):
    """Create a new secure session."""
    session_id = str(uuid.uuid4())
    ACTIVE_SESSIONS[session_id] = {
        "user_id": user['user_id'],
        "username": user['username'],
        "email": user['email'],
        "role": user['role'],
        "expires_at": (datetime.now() + timedelta(days=7)).isoformat()
    }
    return session_id


def get_session_user(session_id):
    """Get user from session (validate expiration)."""
    if session_id not in ACTIVE_SESSIONS:
        return None
    
    session = ACTIVE_SESSIONS[session_id]
    if datetime.fromisoformat(session['expires_at']) < datetime.now():
        del ACTIVE_SESSIONS[session_id]
        return None
    
    return session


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
            # Create session
            session_id = create_session(user)
            
            # Create response with secure HTTP-only cookie
            response = make_response(jsonify({
                "status": "success",
                "message": "Login successful"
            }))
            
            response.set_cookie(
                'session_id',
                session_id,
                httponly=True,           # ✓ Prevents XSS attacks
                secure=False,            # Change to True in production (HTTPS only)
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
    """Logout user - clear session."""
    try:
        session_id = request.cookies.get('session_id')
        if session_id and session_id in ACTIVE_SESSIONS:
            del ACTIVE_SESSIONS[session_id]
        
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
        data = get_dashboard_data()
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
        limit = request.args.get("limit", None)
        patients = get_all_patients(limit=int(limit) if limit else None)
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
        patient = get_patient_by_id(patient_id)
        if not patient:
            return jsonify({"status": "error", "message": "Patient not found"}), 404
        return jsonify({"status": "success", "patient": patient})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/patient", methods=["POST"])
@require_auth
def add_patient_route():
    try:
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

        patient_id = add_patient(data)
        return jsonify({"status": "success", "patient_id": patient_id, "message": "Patient added successfully"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/patient/<int:patient_id>", methods=["DELETE"])
@require_auth
def delete_patient_route(patient_id):
    try:
        delete_patient(patient_id)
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


# ─────────────────────────────
# MEDICINES
# ─────────────────────────────
@app.route("/medicines", methods=["GET"])
@require_auth
def medicines_list():
    try:
        patient_id = request.args.get("patient_id")
        meds = get_medicines(patient_id=int(patient_id) if patient_id else None)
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
            med_id = add_medicine(med_data)
            inserted.append(med_id)

        return jsonify({"status": "success", "inserted": len(inserted)})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/<int:med_id>", methods=["DELETE"])
@require_auth
def delete_medicine_route(med_id):
    try:
        delete_medicine(med_id)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/<int:med_id>/stock", methods=["POST"])
@require_auth
def update_stock_route(med_id):
    try:
        data  = request.get_json()
        stock = data.get("stock")
        if stock is None or stock < 0:
            return jsonify({"status": "error", "message": "Invalid stock value"}), 400
        update_medicine_stock(med_id, stock)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/medicines/low-stock", methods=["GET"])
@require_auth
def low_stock_route():
    try:
        threshold = int(request.args.get("threshold", 5))
        meds = get_low_stock_medicines(threshold)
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
        username = request.current_user["username"]
        # Get or create personal patient record for this user
        personal_patient_id = get_user_personal_patient_id(user_id, username)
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
        username = request.current_user["username"]
        med_name = request.form.get("medName", "").strip()
        dosage = request.form.get("dosage", "").strip()
        time_val = request.form.get("time", "").strip()
        frequency = request.form.get("frequency", "").strip()
        stock = request.form.get("stock", "0").strip()
        
        if not med_name:
            return jsonify({"status": "error", "message": "Medicine name is required"}), 400
        
        # Get or create personal patient record for this user
        personal_patient_id = get_user_personal_patient_id(user_id, username)
        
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
        reminders = get_todays_reminders()
        return jsonify({"status": "success", "reminders": reminders})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/reminders", methods=["GET"])
@require_auth
def reminders_all():
    try:
        patient_id = request.args.get("patient_id")
        reminders  = get_all_reminders(patient_id=int(patient_id) if patient_id else None)
        return jsonify({"status": "success", "reminders": reminders})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/reminders/<int:reminder_id>/taken", methods=["POST"])
@require_auth
def mark_taken_route(reminder_id):
    try:
        mark_reminder_taken(reminder_id)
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
        notifs = get_notifications()
        return jsonify({"status": "success", "notifications": notifs})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─────────────────────────────
# RUN
# ─────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=5000)