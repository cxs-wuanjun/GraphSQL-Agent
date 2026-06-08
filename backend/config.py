import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv(override=True)

# ===== 数据库配置 =====
# 统一使用绝对路径以避免运行目录不同导致的路径问题
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) # test2sql 根目录
DB_NAME = "my_database.db"
DB_PATH = os.path.join(BASE_DIR, "backend", "db", DB_NAME)

# 确保 db 目录存在
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

# ===== LLM 配置 =====
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen-plus")

if not LLM_API_KEY:
    import warnings
    warnings.warn("未设置 LLM_API_KEY 环境变量，请检查 .env 文件。")
