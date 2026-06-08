import sqlite3
import os

db_path = os.path.join("backend", "db", "my_database.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()
print("Tables in database:")
for t in tables:
    print(f" - {t[0]}")
    cursor.execute(f"PRAGMA table_info({t[0]});")
    cols = cursor.fetchall()
    print(f"   Columns: {[c[1] for c in cols]}")

conn.close()
