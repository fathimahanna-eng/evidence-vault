from app import app, db
import sqlite3
import os

db_path = os.path.join('instance', 'evidence.db')
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    try:
        c.execute('ALTER TABLE user ADD COLUMN email VARCHAR(120)')
        print("Added email column to user table.")
    except sqlite3.OperationalError as e:
        print("Info (Adding email):", e)
    conn.commit()
    conn.close()

with app.app_context():
    db.create_all()
    print("Database synced with models!")