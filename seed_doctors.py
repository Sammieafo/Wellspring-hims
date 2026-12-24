import os
import re
import sqlite3
import sys

TARGET_TOTAL = 10
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")

SAMPLE_DOCTORS = [
    ("Dr. Babatunde Adewale", "General Medicine"),
    ("Dr. Chiamaka Okafor", "Pediatrics"),
    ("Dr. Musa Abdullahi", "Internal Medicine"),
    ("Dr. Oluwatobi Fashanu", "Cardiology"),
    ("Dr. Adaobi Nnadi", "Obstetrics & Gynecology"),
    ("Dr. Umaru Danladi", "General Surgery"),
    ("Dr. Folake Akinyemi", "Dermatology"),
    ("Dr. Chukwuemeka Obi", "Orthopedics"),
    ("Dr. Zainab Usman", "Neurology"),
    ("Dr. Kehinde Olawale", "Ophthalmology"),
    ("Dr. Nnamdi Eze", "ENT"),
    ("Dr. Aisha Mohammed", "Psychiatry"),
    ("Dr. Tayo Aladesanmi", "Family Medicine"),
    ("Dr. Ugochi Nwankwo", "Radiology"),
    ("Dr. Kabiru Ibrahim", "Emergency Medicine"),
]

def main():
    if not os.path.exists(DB_PATH):
        print(f"Could not find {DB_PATH}. Run 'python database.py' first.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    columns_info = cur.execute("PRAGMA table_info(users)").fetchall()
    if not columns_info:
        print("Table 'users' was not found in hospital.db.")
        conn.close()
        sys.exit(1)

    col_names = {row[1] for row in columns_info}
    pwd_col = next((c for c in ("password_hash", "password") if c in col_names), None)
    if pwd_col is None:
        print("Could not find a password column in 'users'. Found:", sorted(col_names))
        conn.close()
        sys.exit(1)

    base_cols = [
        "username",
        pwd_col,
        "full_name",
        "role",
        "specialty",
        "department",
        "email",
        "phone",
    ]
    insert_cols = [c for c in base_cols if c in col_names]

    missing_required = [
        row[1]
        for row in columns_info
        if row[1] not in insert_cols
        and row[3] == 1  # NOT NULL
        and row[4] is None  # no DEFAULT value
        and row[5] == 0  # not PRIMARY KEY
    ]
    if missing_required:
        print("Unexpected required column(s) found:", missing_required)
        print("Share database.py so the script can fill them in.")
        conn.close()
        sys.exit(1)

    # Reuse password hash/format and role casing from existing doctor (or any user)
    sample_row = cur.execute(
        f"SELECT {pwd_col}, role FROM users WHERE LOWER(role) = 'doctor' LIMIT 1"
    ).fetchone()
    if sample_row is None:
        fallback = cur.execute(f"SELECT {pwd_col} FROM users LIMIT 1").fetchone()
        if fallback is None:
            print("No existing users found in hospital.db. Run 'python database.py' first.")
            conn.close()
            sys.exit(1)
        sample_pwd, doctor_role = fallback[0], "doctor"
    else:
        sample_pwd, doctor_role = sample_row[0], sample_row[1]

    existing_count = cur.execute(
        "SELECT COUNT(*) FROM users WHERE LOWER(role) = 'doctor'"
    ).fetchone()[0]
    if existing_count >= TARGET_TOTAL:
        print(f"Already have {existing_count} doctors — nothing added.")
        conn.close()
        return

    existing_usernames = {
        str(row[0]).strip().lower()
        for row in cur.execute("SELECT username FROM users").fetchall()
        if row[0] is not None
    }
    existing_names = {
        str(row[0]).strip().lower()
        for row in cur.execute("SELECT full_name FROM users").fetchall()
        if row[0] is not None
    }
    existing_emails = set()
    if "email" in col_names:
        existing_emails = {
            str(row[0]).strip().lower()
            for row in cur.execute("SELECT email FROM users").fetchall()
            if row[0] is not None
        }
    existing_phones = set()
    if "phone" in col_names:
        existing_phones = {
            str(row[0]).strip()
            for row in cur.execute("SELECT phone FROM users").fetchall()
            if row[0] is not None
        }

    max_num = 0
    for uname in existing_usernames:
        match = re.fullmatch(r"doctor(\d+)", uname)
        if match:
            max_num = max(max_num, int(match.group(1)))
    next_num = max(max_num, existing_count) + 1

    needed = TARGET_TOTAL - existing_count
    placeholders = ", ".join(["?"] * len(insert_cols))
    col_sql = ", ".join(insert_cols)
    sql = f"INSERT INTO users ({col_sql}) VALUES ({placeholders})"

    added = 0
    for full_name, specialty in SAMPLE_DOCTORS:
        if added >= needed:
            break
        if full_name.lower() in existing_names:
            continue

        while True:
            username = f"doctor{next_num}"
            email = f"{username}@wellspringhims.local"
            phone = f"0809000{200 + next_num}"
            next_num += 1
            if (
                username in existing_usernames
                or email in existing_emails
                or phone in existing_phones
            ):
                continue
            break

        row_data = {
            "username": username,
            pwd_col: sample_pwd,
            "full_name": full_name,
            "role": doctor_role,
            "specialty": specialty,
            "department": specialty,
            "email": email,
            "phone": phone,
        }
        cur.execute(sql, [row_data[c] for c in insert_cols])

        existing_usernames.add(username)
        existing_names.add(full_name.lower())
        existing_emails.add(email)
        existing_phones.add(phone)
        added += 1

    conn.commit()
    final_count = cur.execute(
        "SELECT COUNT(*) FROM users WHERE LOWER(role) = 'doctor'"
    ).fetchone()[0]
    conn.close()
    print(f"Done! Added {added} doctors. Total doctors now: {final_count}")

if __name__ == "__main__":
    main()