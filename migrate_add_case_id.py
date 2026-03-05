"""
One-time migration script.
Run once: python migrate_add_case_id.py
Adds the 'case_id' column to the 'evidence' table in evidence.db.
Existing rows will receive the default value 'UNASSIGNED'.
"""
import sqlite3
import os

db_path = os.path.join('instance', 'evidence.db')

if not os.path.exists(db_path):
    print("Database not found at", db_path)
    print("This is normal if you have never run the Flask app yet.")
    print("Flask will create the DB with the correct schema automatically on first run.")
else:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(evidence)")
    cols = [row[1] for row in cursor.fetchall()]

    if 'case_id' in cols:
        print("'case_id' column already exists. No migration needed.")
    else:
        cursor.execute(
            "ALTER TABLE evidence ADD COLUMN case_id VARCHAR(100) NOT NULL DEFAULT 'UNASSIGNED'"
        )
        conn.commit()
        print("Migration successful: 'case_id' column added to evidence table.")
        print("Existing evidence rows have been set to case_id = 'UNASSIGNED'.")

    conn.close()

print("Done.")
