import sqlite3
import os

db_path = os.path.join("backend", "db", "my_database.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()
cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table';")
results = cursor.fetchall()
for row in results:
    print(f"Name: {repr(row[0])}, SQL is None? {row[1] is None}")
    if row[1] is not None:
        print(f"SQL starts with: {row[1][:30]}")
conn.close()
