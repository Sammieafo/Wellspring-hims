import os
import sqlite3
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()

    # 1. Users (Staff accounts)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'receptionist', 'doctor', 'pharmacist'))
        )
    """)

    # 2. Patients
    cur.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_code TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            dob TEXT NOT NULL,
            gender TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 3. Appointments
    cur.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            doctor_id INTEGER NOT NULL,
            scheduled_at TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Scheduled'
                CHECK (status IN ('Scheduled', 'Checked-In', 'Completed', 'Cancelled')),
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
            FOREIGN KEY (doctor_id) REFERENCES users(user_id)
        )
    """)

    # 4. Medical Records
    cur.execute("""
        CREATE TABLE IF NOT EXISTS medical_records (
            record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            appointment_id INTEGER NOT NULL,
            doctor_id INTEGER NOT NULL,
            vitals TEXT,
            diagnosis TEXT NOT NULL,
            clinical_notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
            FOREIGN KEY (appointment_id) REFERENCES appointments(appointment_id),
            FOREIGN KEY (doctor_id) REFERENCES users(user_id)
        )
    """)

    # 5. Medications (Pharmacy inventory)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS medications (
            drug_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            dosage_form TEXT NOT NULL,
            stock_qty INTEGER NOT NULL DEFAULT 0,
            reorder_level INTEGER NOT NULL DEFAULT 15
        )
    """)

    # 6. Prescriptions (Connects Medical Records -> Pharmacy)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS prescriptions (
            prescription_id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL,
            patient_id INTEGER NOT NULL,
            drug_id INTEGER NOT NULL,
            dosage_instructions TEXT NOT NULL,
            qty INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK (status IN ('Pending', 'Dispensed')),
            dispensed_at TIMESTAMP,
            FOREIGN KEY (record_id) REFERENCES medical_records(record_id),
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
            FOREIGN KEY (drug_id) REFERENCES medications(drug_id)
        )
    """)

    # Seed sample staff accounts (password for all demo accounts is 1234)
    if cur.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        default_pw = generate_password_hash("1234", method="pbkdf2:sha256")
        users = [
            ("System Admin", "admin", default_pw, "admin"),
            ("Grace Ojo", "reception", default_pw, "receptionist"),
            ("Dr. Adeola Balogun", "doctor1", default_pw, "doctor"),
            ("Dr. Emeka Nwosu", "doctor2", default_pw, "doctor"),
            ("Pharm. Zainab Yusuf", "pharmacy", default_pw, "pharmacist"),
        ]
        cur.executemany(
            "INSERT INTO users (full_name, username, password_hash, role) VALUES (?, ?, ?, ?)",
            users,
        )

    # Seed sample patients
    if cur.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0:
        patients = [
            ("PAT-0001", "Chinedu Okafor", "1992-04-15", "Male", "08031234567", "Akure, Ondo State"),
            ("PAT-0002", "Fatima Bello", "1998-09-22", "Female", "08059876543", "Ibadan, Oyo State"),
            ("PAT-0003", "Tosin Adeyemi", "1985-11-03", "Male", "08091112233", "Idanre, Ondo State"),
        ]
        cur.executemany(
            "INSERT INTO patients (patient_code, full_name, dob, gender, phone, address) VALUES (?, ?, ?, ?, ?, ?)",
            patients,
        )

    # Seed sample medications
    if cur.execute("SELECT COUNT(*) FROM medications").fetchone()[0] == 0:
        medications = [
            ("Paracetamol 500mg", "Tablet", 100, 20),
            ("Amoxicillin 500mg", "Capsule", 60, 15),
            ("Ibuprofen 400mg", "Tablet", 80, 20),
            ("Artemether-Lumefantrine 20/120mg", "Tablet", 50, 15),
            ("Metformin 500mg", "Tablet", 90, 20),
            ("Amlodipine 5mg", "Tablet", 70, 15),
            ("Omeprazole 20mg", "Capsule", 12, 15),
            ("Ciprofloxacin 500mg", "Tablet", 45, 10),
            ("Cetirizine 10mg", "Tablet", 65, 15),
            ("ORS Sachet", "Powder", 120, 25),
        ]
        cur.executemany(
            "INSERT INTO medications (name, dosage_form, stock_qty, reorder_level) VALUES (?, ?, ?, ?)",
            medications,
        )

    # Seed sample appointments, a medical record, and a pending prescription
    if cur.execute("SELECT COUNT(*) FROM appointments").fetchone()[0] == 0:
        doc1_id = cur.execute("SELECT user_id FROM users WHERE username = 'doctor1'").fetchone()[0]
        doc2_id = cur.execute("SELECT user_id FROM users WHERE username = 'doctor2'").fetchone()[0]
        pat1_id = cur.execute("SELECT patient_id FROM patients WHERE patient_code = 'PAT-0001'").fetchone()[0]
        pat2_id = cur.execute("SELECT patient_id FROM patients WHERE patient_code = 'PAT-0002'").fetchone()[0]
        pat3_id = cur.execute("SELECT patient_id FROM patients WHERE patient_code = 'PAT-0003'").fetchone()[0]
        malaria_drug_id = cur.execute(
            "SELECT drug_id FROM medications WHERE name = 'Artemether-Lumefantrine 20/120mg'"
        ).fetchone()[0]

        cur.execute(
            "INSERT INTO appointments (patient_id, doctor_id, scheduled_at, reason, status) VALUES (?, ?, ?, ?, ?)",
            (pat1_id, doc1_id, "2026-12-22 09:30", "Fever and headache", "Completed"),
        )
        appt1_id = cur.lastrowid

        cur.execute(
            "INSERT INTO appointments (patient_id, doctor_id, scheduled_at, reason, status) VALUES (?, ?, ?, ?, ?)",
            (pat2_id, doc2_id, "2026-12-22 11:00", "Routine check-up", "Checked-In"),
        )
        cur.execute(
            "INSERT INTO appointments (patient_id, doctor_id, scheduled_at, reason, status) VALUES (?, ?, ?, ?, ?)",
            (pat3_id, doc1_id, "2026-12-23 10:00", "Follow-up consultation", "Scheduled"),
        )

        cur.execute(
            """
            INSERT INTO medical_records (patient_id, appointment_id, doctor_id, vitals, diagnosis, clinical_notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                pat1_id,
                appt1_id,
                doc1_id,
                "BP: 120/80, Temp: 38.2°C, Pulse: 88 bpm",
                "Mild Malaria",
                "Advised adequate rest and plenty of fluids.",
            ),
        )
        rec1_id = cur.lastrowid

        cur.execute(
            """
            INSERT INTO prescriptions (record_id, patient_id, drug_id, dosage_instructions, qty, status)
            VALUES (?, ?, ?, ?, ?, 'Pending')
            """,
            (rec1_id, pat1_id, malaria_drug_id, "1 tablet twice daily for 3 days", 6),
        )

    conn.commit()
    conn.close()
    print(f"Database initialized successfully at: {DB_PATH}")

if __name__ == "__main__":
    init_db()