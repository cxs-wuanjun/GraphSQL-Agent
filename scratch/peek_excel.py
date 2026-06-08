import pandas as pd
import os

file_path = r"d:\python_project\Agent_\test2sql\test2sql\data\Nanjing\路网流量\26_10\工作日\全天\路段\排行列表 - 2026-04-14T173056.887.xlsx"

try:
    df = pd.read_excel(file_path)
    print("Columns:", df.columns.tolist())
    print("\nFirst 5 rows:")
    print(df.head().to_string())
except Exception as e:
    print(f"Error: {e}")
