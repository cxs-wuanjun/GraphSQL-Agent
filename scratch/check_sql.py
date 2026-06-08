import os
import sqlite3

db_path = os.path.join("backend", "db", "my_database.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()
cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name LIKE 'traffic_%';")
results = cursor.fetchall()
for row in results:
    print(f"Table: {row[0]}")
    print(f"SQL: {row[1]}")
    print("-" * 20)
conn.close()
