import sqlite3
import os

db_path = os.path.join("backend", "db", "my_database.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()
cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table';")
results = cursor.fetchall()
for row in results:
    if "traffic_" in row[0]:
        print(f"Table: {row[0]}")
        print(f"SQL: {row[1]}")
        print("-" * 20)
conn.close()
