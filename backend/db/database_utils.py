# 导入必要的库
import json  # 用于处理JSON数据
import os  # 用于操作系统相关功能
import sqlite3  # SQLite数据库操作
import pandas as pd  # 数据处理库
from sqlalchemy import create_engine, text  # SQLAlchemy数据库工具

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH


def get_db_engine():
    """创建并返回一个SQLAlchemy引擎对象，用于连接SQLite数据库"""
    return create_engine(f"sqlite:///{DB_PATH}")


def get_db_connection():
    """创建并返回一个sqlite3数据库连接对象"""
    return sqlite3.connect(DB_PATH)


def get_schema(engine):
    """获取数据库的表结构定义"""
    with engine.connect() as connection:
        result = connection.execute(text("SELECT sql FROM sqlite_master WHERE type='table';"))
        schema = "\n".join([row[0] for row in result])
    return schema


def get_relevant_schema(engine, query: str) -> str:
    """根据查询意图获取相关的表结构定义，避免将所有表发给LLM造成Token浪费和幻觉"""
    with engine.connect() as connection:
        result = connection.execute(text("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"))
        
        traffic_keywords = ["交通", "拥堵", "流量", "路口", "路段", "南京", "体检", "区域", "路线", "速度", "指数"]
        ecommerce_keywords = ["商品", "订单", "客户", "销量", "卖家", "购买", "支付", "评价", "物流"]
        
        is_traffic = any(kw in query for kw in traffic_keywords)
        is_ecommerce = any(kw in query for kw in ecommerce_keywords)
        
        schemas = []
        for row in result:
            name, sql = row[0], row[1]
            if name.startswith('traffic_'):
                if is_traffic or not is_ecommerce:
                    schemas.append(sql)
            else:
                if is_ecommerce or not is_traffic:
                    schemas.append(sql)
                    
        return "\n".join(schemas)


def load_data(conn, file_path='data/schema.sql'):
    """从JSON文件加载数据并写入数据库
    参数:
        conn: 数据库连接对象
        file_path: JSON数据文件路径
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)  # 加载JSON数据

    table_name = data['table_name']  # 获取表名
    columns = data['column_names']  # 获取列名列表
    types = data['column_types']  # 获取列类型列表
    rows = data['sample_rows']  # 获取示例数据行

    # 生成建表SQL语句
    create_table_sql = f"CREATE TABLE IF NOT EXISTS {table_name} (\n"
    create_table_sql += ",\n".join([
        f"    {col} {col_type}" for col, col_type in zip(columns, types)
    ])
    create_table_sql += "\n);"

    # 生成插入数据SQL语句
    insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({', '.join(['?'] * len(columns))})"

    # 执行数据库操作
    cursor = conn.cursor()
    cursor.execute(create_table_sql)  # 创建表
    for row in rows:
        values = [row.get(col, None) for col in columns]  # 获取每行的值
        cursor.execute(insert_sql, values)  # 插入数据

    print(f"数据成功写入 SQLite 数据库中的表：{table_name}")


def exec_sql_file(conn, filepath):
    """执行SQL脚本文件
    参数:
        conn: 数据库连接对象
        filepath: SQL脚本文件路径
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        sql_script = f.read()  # 读取SQL脚本
    conn.executescript(sql_script)  # 执行SQL脚本


def setup_database(schema_path='schema.sql', data_path=os.path.join(os.path.dirname(__file__), "..", "db", "data"),
                   db_path=DB_PATH):
    """初始化数据库，包括表结构和示例数据
    参数:
        schema_path: 表结构SQL文件路径
        data_path: 数据文件目录路径
        db_path: 数据库文件路径
    """
    # 如果数据库文件已存在，则跳过初始化，防止覆盖新导入的数据
    if os.path.exists(db_path):
        print(f"数据库文件 {db_path} 已存在，跳过初始化。")
        return

    conn = sqlite3.connect(db_path)  # 创建数据库连接

    # 初始化表结构
    exec_sql_file(conn, data_path + os.sep + schema_path)

    # 加载所有JSON数据文件
    print(data_path)
    files = os.listdir(data_path)
    for file in files:
        if file.endswith(".json"):
            load_data(conn, data_path + os.sep + file)

    conn.commit()  # 提交事务
    conn.close()  # 关闭连接
    print(f"数据库初始化完成，包含结构和示例数据，文件：{db_path}")


def execute_sql_query(sql_query: str):
    """执行SQL查询并返回结果
    参数:
        sql_query: SQL查询语句
    返回:
        元组(结果DataFrame, 错误信息)，成功时错误信息为None，失败时结果为None
    """
    engine = get_db_engine()
    try:
        with engine.connect() as connection:
            result = pd.read_sql_query(text(sql_query), connection)  # 使用pandas执行查询
        return result, None  # 返回数据和空错误
    except Exception as e:
        print(f"SQL Execution Error: {e}")
        return None, str(e)  # 返回空数据和错误信息


def get_db_schema_details(db_path=DB_PATH):
    """获取数据库的详细结构信息

    参数:
        db_path: 数据库文件路径

    返回:
        元组(结构字典, 错误信息)，成功时错误信息为None，失败时结构字典为None
    """
    if not os.path.exists(db_path):
        return None, f"错误：数据库文件未找到于 '{db_path}'"

    schema_details = {}
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 获取所有用户表名（排除SQLite内部表）
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = cursor.fetchall()

        # 获取每个表的列信息
        for table_name_tuple in tables:
            table_name = table_name_tuple[0]
            schema_details[table_name] = []

            # 使用PRAGMA获取表结构信息
            cursor.execute(f"PRAGMA table_info('{table_name}');")
            columns = cursor.fetchall()
            for col in columns:
                col_info = {
                    "name": col[1],  # 列名
                    "type": col[2],  # 数据类型
                    "not_null": bool(col[3]),  # 是否非空
                    "default_value": col[4],  # 默认值
                    "is_pk": bool(col[5])  # 是否主键
                }
                schema_details[table_name].append(col_info)
        conn.close()
        return schema_details, None
    except sqlite3.Error as e:
        return None, f"SQLite 错误: {e}"
    except Exception as e:
        return None, f"获取数据库结构时发生未知错误: {e}"


if __name__ == '__main__':
    # 当直接运行此脚本时，初始化数据库
    setup_database()

# 这段代码是一个用于操作 SQLite 数据库的 Python 工具集，主要功能包括数据库初始化、数据加载、查询执行和结构查看等。以下是具体功能分析：
#
# 1. **数据库连接管理**：
#    - `get_db_engine()`：创建并返回 SQLAlchemy 引擎
#    - `get_db_connection()`：创建并返回原生 SQLite3 连接
#
# 2. **数据库初始化**：
#    - `setup_database()`：主初始化函数，会：
#      - 删除现有数据库文件（如果存在）
#      - 创建新数据库
#      - 执行 schema.sql 文件创建表结构
#      - 加载 data 目录下的所有 JSON 数据文件
#
# 3. **数据加载功能**：
#    - `load_data()`：从 JSON 文件加载数据到数据库
#      - 解析 JSON 文件（包含表名、列名、类型和示例数据）
#      - 自动生成并执行 CREATE TABLE 语句
#      - 插入所有示例数据
#
# 4. **SQL 执行功能**：
#    - `exec_sql_file()`：执行 SQL 脚本文件
#    - `execute_sql_query()`：执行任意 SQL 查询并返回 pandas DataFrame
#
# 5. **数据库结构查看**：
#    - `get_schema()`：获取数据库表结构（返回建表语句）
#    - `get_db_schema_details()`：获取更详细的表结构信息（列名、类型、约束等）
#
# 6. **文件结构**：
#    - 预期项目结构：
#      ```
#      /项目根目录
#        /db
#          my_database.db (数据库文件)
#          schema.sql (表结构定义)
#          /data
#            *.json (数据文件)
#      ```
#
# 7. **主程序**：
#    - 当直接运行脚本时 (`__name__ == '__main__'`)，会自动调用 `setup_database()` 初始化数据库
#
# 这个工具集特别适合以下场景：
# - 快速创建和初始化 SQLite 数据库
# - 从 JSON 格式批量导入数据
# - 开发和测试时快速重建数据库环境
# - 提供便捷的数据库查询和结构查看功能
#
# 注意：代码中有一处被注释掉的 `from config import DATA_DIR`，说明可能有额外的配置系统，但当前未使用。