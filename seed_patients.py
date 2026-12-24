import os
import re
import sqlite3
import sys

TARGET_TOTAL = 40
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")

SAMPLE_PATIENTS = [
    ("Adebayo Ogunleye", "1988-03-14", "Male", "08030000101", "12 Allen Avenue, Ikeja, Lagos"),
    ("Ngozi Eze", "1994-07-22", "Female", "08060000102", "25 Independence Layout, Enugu"),
    ("Ibrahim Musa", "1981-11-05", "Male", "08050000103", "8 Ahmadu Bello Way, Kaduna"),
    ("Funmilayo Adeyinka", "1990-01-19", "Female", "08120000104", "17 Ring Road, Ibadan"),
    ("Emeka Nwosu", "1985-09-30", "Male", "07030000105", "4 Aba Road, Port Harcourt"),
    ("Amina Abdullahi", "1996-04-11", "Female", "08090000106", "31 Aminu Kano Crescent, Abuja"),
    ("Oluwaseun Balogun", "1992-12-03", "Male", "08160000107", "9 Bodija Estate, Ibadan"),
    ("Chidinma Okonkwo", "1999-06-27", "Female", "07060000108", "14 Zik Avenue, Awka"),
    ("Sadiq Mohammed", "1979-08-15", "Male", "08020000109", "21 Sultan Road, Kano"),
    ("Kemi Oladapo", "1987-02-28", "Female", "08130000110", "6 Ogunlana Drive, Surulere, Lagos"),
    ("Uchechukwu Okafor", "1991-10-09", "Male", "08070000111", "18 Owerri Road, Onitsha"),
    ("Zainab Garba", "1995-05-16", "Female", "09030000112", "3 Wuse II Street, Abuja"),
    ("Rotimi Akintola", "1976-07-04", "Male", "08030000113", "40 Ijebu Road, Abeokuta"),
    ("Amaka Nwachukwu", "1993-09-21", "Female", "08140000114", "11 Trans-Amadi Layout, Port Harcourt"),
    ("Yusuf Danjuma", "1984-12-12", "Male", "07080000115", "27 Yakubu Gowon Way, Jos"),
    ("Bukola Fashola", "1997-03-08", "Female", "08080000116", "15 Admiralty Way, Lekki, Lagos"),
    ("Chukwudi Anya", "1989-11-25", "Male", "08100000117", "7 Okpara Avenue, Enugu"),
    ("Halima Sani", "2000-01-30", "Female", "09020000118", "22 Murtala Mohammed Way, Kano"),
    ("Damilola Ajayi", "1998-06-14", "Male", "08050000119", "19 Ring Road, Benin City"),
    ("Ifeoma Umeh", "1986-04-02", "Female", "08180000120", "5 Hospital Road, Aba"),
    ("Mustapha Bello", "1974-10-18", "Male", "07010000121", "34 Gwarinpa Estate, Abuja"),
    ("Titilayo Olatunji", "1983-08-29", "Female", "08060000122", "10 Unity Road, Ilorin"),
    ("Obinna Igwe", "1992-05-07", "Male", "08150000123", "16 Douglas Road, Owerri"),
    ("Rukayat Lawal", "1994-11-11", "Female", "09060000124", "28 Challenge Area, Ibadan"),
    ("Gbenga Ogundipe", "1980-02-17", "Male", "08020000125", "13 Ogba Road, Lagos"),
    ("Adaeze Obi", "2001-09-05", "Female", "08110000126", "9 Marian Road, Calabar"),
    ("Kabiru Usman", "1982-06-23", "Male", "07050000127", "45 Constitution Road, Kaduna"),
    ("Folashade Adesina", "1990-12-19", "Female", "08090000128", "20 Station Road, Osogbo"),
    ("Kelechi Onwuka", "1995-03-26", "Male", "08170000129", "2 Nnewi Road, Nnewi"),
    ("Maryam Aliyu", "1993-07-13", "Female", "09090000130", "30 Ahmadu Bello Way, Sokoto"),
    ("Segun Afolayan", "1977-04-28", "Male", "08030000131", "14 Akobo Estate, Ibadan"),
    ("Nneka Chukwu", "1988-10-03", "Female", "08120000132", "7 GRA Phase 2, Port Harcourt"),
    ("Tunde Babatunde", "1986-01-09", "Male", "07040000133", "23 Awolowo Way, Ikeja, Lagos"),
    ("Hauwa Idris", "1997-08-20", "Female", "08070000134", "18 Maiduguri Road, Kano"),
    ("Olamide Ogunwusi", "1999-05-01", "Male", "08130000135", "11 Airport Road, Benin City"),
    ("Blessing Ojoh", "1991-02-14", "Female", "09050000136", "6 Maitama District, Abuja"),
    ("Chidi Nnamdi", "1983-12-06", "Male", "08040000137", "29 Chime Avenue, Enugu"),
    ("Yetunde Alabi", "1978-09-17", "Female", "08160000138", "15 Oko-Erin Road, Ilorin"),
    ("Suleiman Yakubu", "1985-06-30", "Male", "07090000139", "38 Zoo Road, Kano"),
    ("Toyin Adeleke", "2002-03-22", "Female", "08080000140", "4 Victoria Island, Lagos"),
]

def main():
    if not os.path.exists(DB_PATH):
        print(f"Could not find {DB_PATH}. Run 'python database.py' first.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    columns_info = cur.execute("PRAGMA table_info(patients)").fetchall()
    if not columns_info:
        print("Table 'patients' was not found in hospital.db.")
        conn.close()
        sys.exit(1)

    col_names = {row[1] for row in columns_info}
    base_cols = ["patient_code", "full_name", "dob", "gender", "phone", "address"]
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

    existing_count = cur.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    if existing_count >= TARGET_TOTAL:
        print(f"Already have {existing_count} patients — nothing added.")
        conn.close()
        return

    existing_codes = set()
    if "patient_code" in col_names:
        existing_codes = {
            str(row[0])
            for row in cur.execute("SELECT patient_code FROM patients").fetchall()
            if row[0] is not None
        }

    existing_names = {
        str(row[0]).strip().lower()
        for row in cur.execute("SELECT full_name FROM patients").fetchall()
        if row[0] is not None
    }
    existing_phones = set()
    if "phone" in col_names:
        existing_phones = {
            str(row[0]).strip()
            for row in cur.execute("SELECT phone FROM patients").fetchall()
            if row[0] is not None
        }

    max_num = 0
    for code in existing_codes:
        match = re.search(r"(\d+)$", code)
        if match:
            max_num = max(max_num, int(match.group(1)))
    next_num = max(max_num, existing_count) + 1

    needed = TARGET_TOTAL - existing_count
    placeholders = ", ".join(["?"] * len(insert_cols))
    col_sql = ", ".join(insert_cols)
    sql = f"INSERT INTO patients ({col_sql}) VALUES ({placeholders})"

    added = 0
    for full_name, dob, gender, phone, address in SAMPLE_PATIENTS:
        if added >= needed:
            break
        if full_name.lower() in existing_names or phone in existing_phones:
            continue

        patient_code = f"PAT-{next_num:04d}"
        while patient_code in existing_codes:
            next_num += 1
            patient_code = f"PAT-{next_num:04d}"

        row_data = {
            "patient_code": patient_code,
            "full_name": full_name,
            "dob": dob,
            "gender": gender,
            "phone": phone,
            "address": address,
        }
        cur.execute(sql, [row_data[c] for c in insert_cols])

        existing_codes.add(patient_code)
        existing_names.add(full_name.lower())
        existing_phones.add(phone)
        next_num += 1
        added += 1

    conn.commit()
    final_count = cur.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    conn.close()
    print(f"Done! Added {added} patients. Total patients now: {final_count}")

if __name__ == "__main__":
    main()