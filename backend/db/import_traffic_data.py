import os
import pandas as pd
import sqlite3
from sqlalchemy import create_engine

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH

BASE_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "Nanjing")

# 映射字典
TABLE_MAP = {
    "交通拥堵": "traffic_congestion",
    "路口体检": "traffic_intersection_health",
    "路段体检": "traffic_road_section_health",
    "路网流量": "traffic_road_network_flow",
    "路网现状": "traffic_road_network_status",
    "重点区域": "traffic_key_areas"
}

COLUMN_MAP = {
    "序号": "idx",
    "名称": "name",
    "路段名称": "road_name",
    "路口名称": "intersection_name",
    "区域名称": "area_name",
    "指数": "index_value",
    "平均速度": "avg_speed",
    "平均速度km/h": "avg_speed_kmh",
    "拥堵指数": "congestion_index",
    "速度": "speed",
    "日期类型": "day_type",
    "统计周期": "stat_period",
    "统计时段": "time_period",
    "统计对象": "target_type",
    "数据类别": "category",
    "来源文件": "source_file",
    "拥堵里程": "congestion_mileage",
    "拥堵时间": "congestion_time",
    "流量": "flow_volume"
}

def get_engine():
    return create_engine(f"sqlite:///{DB_PATH}")

def clean_column_name(name):
    name = str(name).strip()
    # 先尝试映射
    if name in COLUMN_MAP:
        return COLUMN_MAP[name]
    # 如果没在映射里，进行基础清理
    return name.replace(" ", "_").replace("(", "").replace(")", "").replace("/", "_")

def import_nanjing_data():
    engine = get_engine()
    print(f"开始导入南京交通数据（映射模式），目标数据库: {DB_PATH}")
    
    # 清理旧表（如果需要重新导入）
    with engine.connect() as conn:
        for eng_name in TABLE_MAP.values():
            try:
                from sqlalchemy import text
                conn.execute(text(f"DROP TABLE IF EXISTS {eng_name}"))
            except Exception as e:
                print(f"清理表 {eng_name} 失败: {e}")

    if not os.path.exists(BASE_DATA_DIR):
        print(f"错误: 目录 {BASE_DATA_DIR} 不存在")
        return

    for root, dirs, files in os.walk(BASE_DATA_DIR):
        for file in files:
            if file.endswith(".xlsx") and not file.startswith("~$"):
                file_path = os.path.join(root, file)
                
                relative_path = os.path.relpath(file_path, BASE_DATA_DIR)
                path_parts = relative_path.split(os.sep)
                
                category_cn = path_parts[0] if len(path_parts) > 0 else "Unknown"
                period = path_parts[1] if len(path_parts) > 1 else "Unknown"
                day_type = path_parts[2] if len(path_parts) > 2 else "Unknown"
                time_period = path_parts[3] if len(path_parts) > 3 else "Unknown"
                target_type = path_parts[4] if len(path_parts) > 4 else "Unknown"
                
                table_name = TABLE_MAP.get(category_cn, f"traffic_other")
                
                try:
                    df = pd.read_excel(file_path)
                    
                    # 批量映射列名
                    df.columns = [clean_column_name(col) for col in df.columns]
                    
                    df['category_cn'] = category_cn
                    df['stat_period'] = period
                    df['day_type'] = day_type
                    df['time_period'] = time_period
                    df['target_type'] = target_type
                    df['source_file'] = file
                    
                    df.to_sql(table_name, engine, if_exists='append', index=False)
                    print(f"成功: {file} -> {table_name} ({len(df)} rows)")
                    
                except Exception as e:
                    print(f"失败 {file}: {e}")

if __name__ == "__main__":
    import_nanjing_data()
    print("\n南京交通数据映射导入完成。")
