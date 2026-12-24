import sqlite3
from functools import wraps

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database import get_connection, init_db

app = Flask(__name__)
app.secret_key = "hospital-hims-local-secret-key"

VALID_APPT_STATUSES = ("Scheduled", "Checked-In", "Completed", "Cancelled")

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped

def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if session.get("role") not in allowed_roles:
                flash("You do not have permission for that action.", "danger")
                return redirect(request.referrer or url_for("dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["user_id"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    conn = get_connection()

    stats = {
        "patients": conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0],
        "appointments": conn.execute(
            "SELECT COUNT(*) FROM appointments WHERE status IN ('Scheduled', 'Checked-In')"
        ).fetchone()[0],
        "records": conn.execute("SELECT COUNT(*) FROM medical_records").fetchone()[0],
        "pending_rx": conn.execute(
            "SELECT COUNT(*) FROM prescriptions WHERE status = 'Pending'"
        ).fetchone()[0],
    }

    upcoming_appointments = conn.execute(
        """
        SELECT a.appointment_id, a.scheduled_at, a.reason, a.status,
               p.patient_id, p.patient_code, p.full_name AS patient_name,
               u.full_name AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.patient_id
        JOIN users u ON a.doctor_id = u.user_id
        WHERE a.status IN ('Scheduled', 'Checked-In')
        ORDER BY a.scheduled_at ASC
        LIMIT 5
        """
    ).fetchall()

    low_stock_meds = conn.execute(
        """
        SELECT * FROM medications
        WHERE stock_qty <= reorder_level
        ORDER BY stock_qty ASC
        """
    ).fetchall()

    conn.close()
    return render_template(
        "dashboard.html",
        stats=stats,
        upcoming_appointments=upcoming_appointments,
        low_stock_meds=low_stock_meds,
    )

# ---------------- MODULE 1: PATIENT REGISTRATION ---------------- #

@app.route("/patients", methods=["GET", "POST"])
@login_required
def patients():
    conn = get_connection()

    if request.method == "POST":
        if session.get("role") not in ("admin", "receptionist"):
            conn.close()
            flash("Only Admin or Receptionist can register patients.", "danger")
            return redirect(url_for("patients"))

        full_name = request.form.get("full_name", "").strip()
        dob = request.form.get("dob", "").strip()
        gender = request.form.get("gender", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        if not (full_name and dob and gender and phone):
            flash("Please fill in all required patient fields.", "warning")
        else:
            max_id = conn.execute("SELECT MAX(patient_id) FROM patients").fetchone()[0]
            next_num = (max_id or 0) + 1
            patient_code = f"PAT-{next_num:04d}"

            try:
                cur = conn.execute(
                    """
                    INSERT INTO patients (patient_code, full_name, dob, gender, phone, address)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (patient_code, full_name, dob, gender, phone, address),
                )
                conn.commit()
                new_id = cur.lastrowid
                conn.close()
                flash(f"Patient registered with ID {patient_code}.", "success")
                return redirect(url_for("patient_detail", patient_id=new_id))
            except sqlite3.IntegrityError:
                flash("Could not generate a unique patient ID. Please try again.", "danger")

    query = request.args.get("q", "").strip()
    if query:
        like_q = f"%{query}%"
        patient_list = conn.execute(
            """
            SELECT * FROM patients
            WHERE patient_code LIKE ? OR full_name LIKE ? OR phone LIKE ?
            ORDER BY patient_id DESC
            """,
            (like_q, like_q, like_q),
        ).fetchall()
    else:
        patient_list = conn.execute(
            "SELECT * FROM patients ORDER BY patient_id DESC"
        ).fetchall()

    conn.close()
    return render_template("patients.html", patients=patient_list, query=query)

@app.route("/patients/<int:patient_id>")
@login_required
def patient_detail(patient_id):
    conn = get_connection()
    patient = conn.execute(
        "SELECT * FROM patients WHERE patient_id = ?", (patient_id,)
    ).fetchone()

    if not patient:
        conn.close()
        flash("Patient not found.", "danger")
        return redirect(url_for("patients"))

    appointments = conn.execute(
        """
        SELECT a.*, u.full_name AS doctor_name
        FROM appointments a
        JOIN users u ON a.doctor_id = u.user_id
        WHERE a.patient_id = ?
        ORDER BY a.scheduled_at DESC
        """,
        (patient_id,),
    ).fetchall()

    records = conn.execute(
        """
        SELECT r.*, u.full_name AS doctor_name, a.scheduled_at
        FROM medical_records r
        JOIN users u ON r.doctor_id = u.user_id
        JOIN appointments a ON r.appointment_id = a.appointment_id
        WHERE r.patient_id = ?
        ORDER BY r.record_id DESC
        """,
        (patient_id,),
    ).fetchall()

    prescriptions = conn.execute(
        """
        SELECT pr.*, m.name AS drug_name, m.dosage_form
        FROM prescriptions pr
        JOIN medications m ON pr.drug_id = m.drug_id
        WHERE pr.patient_id = ?
        ORDER BY pr.prescription_id DESC
        """,
        (patient_id,),
    ).fetchall()

    conn.close()
    return render_template(
        "patient_detail.html",
        patient=patient,
        appointments=appointments,
        records=records,
        prescriptions=prescriptions,
    )

@app.route("/patients/<int:patient_id>/edit", methods=["POST"])
@roles_required("admin", "receptionist")
def edit_patient(patient_id):
    full_name = request.form.get("full_name", "").strip()
    dob = request.form.get("dob", "").strip()
    gender = request.form.get("gender", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()

    if not (full_name and dob and gender and phone):
        flash("Name, date of birth, gender, and phone are required.", "warning")
        return redirect(url_for("patient_detail", patient_id=patient_id))

    conn = get_connection()
    conn.execute(
        """
        UPDATE patients
        SET full_name = ?, dob = ?, gender = ?, phone = ?, address = ?
        WHERE patient_id = ?
        """,
        (full_name, dob, gender, phone, address, patient_id),
    )
    conn.commit()
    conn.close()
    flash("Patient details updated.", "success")
    return redirect(url_for("patient_detail", patient_id=patient_id))

# ---------------- MODULE 2: APPOINTMENTS ---------------- #

@app.route("/appointments", methods=["GET", "POST"])
@login_required
def appointments():
    conn = get_connection()

    if request.method == "POST":
        if session.get("role") not in ("admin", "receptionist"):
            conn.close()
            flash("Only Admin or Receptionist can book appointments.", "danger")
            return redirect(url_for("appointments"))

        patient_id = request.form.get("patient_id", "").strip()
        doctor_id = request.form.get("doctor_id", "").strip()
        scheduled_at = request.form.get("scheduled_at", "").strip().replace("T", " ")
        reason = request.form.get("reason", "").strip()

        if not (patient_id and doctor_id and scheduled_at and reason):
            flash("Please fill in all appointment fields.", "warning")
        else:
            conn.execute(
                """
                INSERT INTO appointments (patient_id, doctor_id, scheduled_at, reason, status)
                VALUES (?, ?, ?, ?, 'Scheduled')
                """,
                (patient_id, doctor_id, scheduled_at, reason),
            )
            conn.commit()
            conn.close()
            flash("Appointment booked successfully.", "success")
            return redirect(url_for("appointments"))

    status_filter = request.args.get("status", "").strip()
    base_query = """
        SELECT a.*, p.patient_code, p.full_name AS patient_name,
               u.full_name AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.patient_id
        JOIN users u ON a.doctor_id = u.user_id
    """
    if status_filter in VALID_APPT_STATUSES:
        appt_list = conn.execute(
            base_query + " WHERE a.status = ? ORDER BY a.scheduled_at DESC",
            (status_filter,),
        ).fetchall()
    else:
        appt_list = conn.execute(
            base_query + " ORDER BY a.scheduled_at DESC"
        ).fetchall()

    patient_list = conn.execute(
        "SELECT patient_id, patient_code, full_name FROM patients ORDER BY full_name ASC"
    ).fetchall()
    doctor_list = conn.execute(
        "SELECT user_id, full_name FROM users WHERE role = 'doctor' ORDER BY full_name ASC"
    ).fetchall()

    conn.close()
    return render_template(
        "appointments.html",
        appointments=appt_list,
        patients=patient_list,
        doctors=doctor_list,
        status_filter=status_filter,
        selected_patient=request.args.get("patient_id", ""),
    )

@app.route("/appointments/<int:appointment_id>/status", methods=["POST"])
@roles_required("admin", "receptionist", "doctor")
def update_appointment_status(appointment_id):
    new_status = request.form.get("status", "").strip()
    if new_status not in VALID_APPT_STATUSES:
        flash("Invalid appointment status.", "danger")
        return redirect(url_for("appointments"))

    conn = get_connection()
    conn.execute(
        "UPDATE appointments SET status = ? WHERE appointment_id = ?",
        (new_status, appointment_id),
    )
    conn.commit()
    conn.close()
    flash(f"Appointment marked as {new_status}.", "success")
    return redirect(request.referrer or url_for("appointments"))

# ---------------- MODULE 3: MEDICAL RECORDS & PRESCRIPTIONS ---------------- #

@app.route("/records", methods=["GET", "POST"])
@login_required
def records():
    conn = get_connection()

    if request.method == "POST":
        if session.get("role") not in ("admin", "doctor"):
            conn.close()
            flash("Only Doctors or Admin can create medical records.", "danger")
            return redirect(url_for("records"))

        appointment_id = request.form.get("appointment_id", "").strip()
        vitals = request.form.get("vitals", "").strip()
        diagnosis = request.form.get("diagnosis", "").strip()
        clinical_notes = request.form.get("clinical_notes", "").strip()
        drug_id = request.form.get("drug_id", "").strip()
        dosage_instructions = request.form.get("dosage_instructions", "").strip()
        qty_raw = request.form.get("qty", "").strip()

        appt = conn.execute(
            "SELECT * FROM appointments WHERE appointment_id = ?", (appointment_id,)
        ).fetchone()

        if not appt or not diagnosis:
            flash("Please choose a valid appointment and enter a diagnosis.", "warning")
        else:
            qty = 0
            prescription_valid = True
            if drug_id:
                try:
                    qty = int(qty_raw)
                except ValueError:
                    qty = 0
                if qty <= 0 or not dosage_instructions:
                    prescription_valid = False
                    flash(
                        "To add a prescription, enter dosage instructions and a quantity greater than 0.",
                        "warning",
                    )

            if prescription_valid:
                doctor_id = (
                    session["user_id"]
                    if session.get("role") == "doctor"
                    else appt["doctor_id"]
                )
                cur = conn.execute(
                    """
                    INSERT INTO medical_records
                        (patient_id, appointment_id, doctor_id, vitals, diagnosis, clinical_notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        appt["patient_id"],
                        appt["appointment_id"],
                        doctor_id,
                        vitals,
                        diagnosis,
                        clinical_notes,
                    ),
                )
                record_id = cur.lastrowid

                if drug_id:
                    conn.execute(
                        """
                        INSERT INTO prescriptions
                            (record_id, patient_id, drug_id, dosage_instructions, qty, status)
                        VALUES (?, ?, ?, ?, ?, 'Pending')
                        """,
                        (
                            record_id,
                            appt["patient_id"],
                            drug_id,
                            dosage_instructions,
                            qty,
                        ),
                    )

                conn.execute(
                    "UPDATE appointments SET status = 'Completed' WHERE appointment_id = ?",
                    (appt["appointment_id"],),
                )
                conn.commit()
                conn.close()
                msg = (
                    "Medical record saved and prescription sent to Pharmacy."
                    if drug_id
                    else "Medical record saved and appointment marked Completed."
                )
                flash(msg, "success")
                return redirect(url_for("records"))

    open_appointments = conn.execute(
        """
        SELECT a.appointment_id, a.scheduled_at, a.reason, a.status,
               p.patient_code, p.full_name AS patient_name,
               u.full_name AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.patient_id
        JOIN users u ON a.doctor_id = u.user_id
        WHERE a.status IN ('Checked-In', 'Scheduled')
        ORDER BY CASE WHEN a.status = 'Checked-In' THEN 0 ELSE 1 END,
                 a.scheduled_at ASC
        """
    ).fetchall()

    medications = conn.execute(
        "SELECT * FROM medications ORDER BY name ASC"
    ).fetchall()

    record_list = conn.execute(
        """
        SELECT r.*, p.patient_code, p.full_name AS patient_name,
               u.full_name AS doctor_name, a.scheduled_at
        FROM medical_records r
        JOIN patients p ON r.patient_id = p.patient_id
        JOIN users u ON r.doctor_id = u.user_id
        JOIN appointments a ON r.appointment_id = a.appointment_id
        ORDER BY r.record_id DESC
        """
    ).fetchall()

    rx_rows = conn.execute(
        """
        SELECT pr.*, m.name AS drug_name
        FROM prescriptions pr
        JOIN medications m ON pr.drug_id = m.drug_id
        ORDER BY pr.prescription_id ASC
        """
    ).fetchall()

    rx_by_record = {}
    for row in rx_rows:
        rx_by_record.setdefault(row["record_id"], []).append(row)

    conn.close()
    return render_template(
        "records.html",
        open_appointments=open_appointments,
        medications=medications,
        records=record_list,
        rx_by_record=rx_by_record,
        selected_appt=request.args.get("appointment_id", ""),
    )

# ---------------- MODULE 4: PHARMACY & INVENTORY ---------------- #

@app.route("/pharmacy")
@login_required
def pharmacy():
    conn = get_connection()

    pending_rx = conn.execute(
        """
        SELECT pr.*, p.patient_code, p.full_name AS patient_name,
               m.name AS drug_name, m.dosage_form, m.stock_qty,
               r.diagnosis, u.full_name AS doctor_name
        FROM prescriptions pr
        JOIN patients p ON pr.patient_id = p.patient_id
        JOIN medications m ON pr.drug_id = m.drug_id
        JOIN medical_records r ON pr.record_id = r.record_id
        JOIN users u ON r.doctor_id = u.user_id
        WHERE pr.status = 'Pending'
        ORDER BY pr.prescription_id ASC
        """
    ).fetchall()

    dispensed_rx = conn.execute(
        """
        SELECT pr.*, p.patient_code, p.full_name AS patient_name,
               m.name AS drug_name, m.dosage_form
        FROM prescriptions pr
        JOIN patients p ON pr.patient_id = p.patient_id
        JOIN medications m ON pr.drug_id = m.drug_id
        WHERE pr.status = 'Dispensed'
        ORDER BY pr.dispensed_at DESC
        LIMIT 20
        """
    ).fetchall()

    medications = conn.execute(
        "SELECT * FROM medications ORDER BY name ASC"
    ).fetchall()

    conn.close()
    return render_template(
        "pharmacy.html",
        pending_rx=pending_rx,
        dispensed_rx=dispensed_rx,
        medications=medications,
    )

@app.route("/pharmacy/dispense/<int:prescription_id>", methods=["POST"])
@roles_required("admin", "pharmacist")
def dispense_prescription(prescription_id):
    conn = get_connection()
    rx = conn.execute(
        """
        SELECT pr.*, m.name AS drug_name, m.stock_qty
        FROM prescriptions pr
        JOIN medications m ON pr.drug_id = m.drug_id
        WHERE pr.prescription_id = ?
        """,
        (prescription_id,),
    ).fetchone()

    if not rx:
        conn.close()
        flash("Prescription not found.", "danger")
        return redirect(url_for("pharmacy"))

    if rx["status"] != "Pending":
        conn.close()
        flash("This prescription has already been dispensed.", "info")
        return redirect(url_for("pharmacy"))

    cur = conn.execute(
        """
        UPDATE medications
        SET stock_qty = stock_qty - ?
        WHERE drug_id = ? AND stock_qty >= ?
        """,
        (rx["qty"], rx["drug_id"], rx["qty"]),
    )

    if cur.rowcount == 0:
        conn.rollback()
        conn.close()
        flash(
            f"Not enough stock for {rx['drug_name']} (needed {rx['qty']}, available {rx['stock_qty']}).",
            "danger",
        )
        return redirect(url_for("pharmacy"))

    conn.execute(
        """
        UPDATE prescriptions
        SET status = 'Dispensed', dispensed_at = CURRENT_TIMESTAMP
        WHERE prescription_id = ?
        """,
        (prescription_id,),
    )
    conn.commit()
    conn.close()
    flash(
        f"Dispensed {rx['qty']} of {rx['drug_name']}. Stock updated automatically.",
        "success",
    )
    return redirect(url_for("pharmacy"))

@app.route("/pharmacy/restock/<int:drug_id>", methods=["POST"])
@roles_required("admin", "pharmacist")
def restock_medication(drug_id):
    try:
        add_qty = int(request.form.get("add_qty", "0"))
    except ValueError:
        add_qty = 0

    if add_qty <= 0:
        flash("Enter a restock quantity greater than 0.", "warning")
        return redirect(url_for("pharmacy"))

    conn = get_connection()
    conn.execute(
        "UPDATE medications SET stock_qty = stock_qty + ? WHERE drug_id = ?",
        (add_qty, drug_id),
    )
    conn.commit()
    conn.close()
    flash(f"Added {add_qty} units to stock.", "success")
    return redirect(url_for("pharmacy"))

@app.route("/pharmacy/medications/add", methods=["POST"])
@roles_required("admin", "pharmacist")
def add_medication():
    name = request.form.get("name", "").strip()
    dosage_form = request.form.get("dosage_form", "").strip()
    try:
        stock_qty = int(request.form.get("stock_qty", "0"))
        reorder_level = int(request.form.get("reorder_level", "15"))
    except ValueError:
        stock_qty = -1
        reorder_level = -1

    if not (name and dosage_form) or stock_qty < 0 or reorder_level < 0:
        flash("Please provide valid medication details.", "warning")
        return redirect(url_for("pharmacy"))

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO medications (name, dosage_form, stock_qty, reorder_level)
            VALUES (?, ?, ?, ?)
            """,
            (name, dosage_form, stock_qty, reorder_level),
        )
        conn.commit()
        flash(f"Added {name} to pharmacy inventory.", "success")
    except sqlite3.IntegrityError:
        flash("That medication already exists in inventory.", "warning")
    finally:
        conn.close()

    return redirect(url_for("pharmacy"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)