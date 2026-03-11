from dotenv import load_dotenv
import os   
from flask import Flask, request, redirect, send_from_directory
import pymysql

# Load environment variables
load_dotenv()

# Flask app
app = Flask(
    __name__,
    static_folder="../frontend",
    static_url_path=""
)

# MySQL connection (WORKING)
db = pymysql.connect(
    host=os.getenv("DB_HOST"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME"),
    
    port=int(os.getenv("DB_PORT"))
)
    

cursor = db.cursor()

print("✅ Flask + MySQL connected successfully")

# Home route
@app.route("/")
def home():
    return "MedAlert backend running 🚀"

# Serve patient page
@app.route("/patient-page")
def patient_page():
    return send_from_directory("../frontend", "patient.html")

# Serve medicine page
@app.route("/medicine")
def medicine_page():
    return send_from_directory("../frontend", "medicine.html")

# Receive patient data
@app.route("/patient", methods=["POST"])
def patient():
    name = request.form.get("patientName")
    age = request.form.get("age")

    cursor.execute(
        "INSERT INTO patients (name, age) VALUES (%s, %s)",
        (name, age)
    )
    db.commit()

    patient_id = cursor.lastrowid

    return redirect(f"/medicine?patient_id={patient_id}&name={name}&age={age}")

# Receive medicines data
@app.route("/medicines", methods=["POST"])
def medicines():
    patient_id = request.form.get("patient_id")

    med_names = request.form.getlist("medName")
    dosages = request.form.getlist("dosage")
    times = request.form.getlist("time")
    frequencies = request.form.getlist("frequency")
    stocks = request.form.getlist("stock")

    for i in range(len(med_names)):
        cursor.execute(
            """
            INSERT INTO medicines
            (patient_id, name, dosage, time, frequency, stock)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                patient_id,
                med_names[i],
                dosages[i],
                times[i],
                frequencies[i],
                stocks[i]
            )
        )

    db.commit()

    return "Medicines saved successfully ✅"

# Run app
if __name__ == "__main__":
    app.run(debug=True)
