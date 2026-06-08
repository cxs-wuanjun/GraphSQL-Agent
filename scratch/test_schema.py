import sys
sys.path.append("backend/db")
from database_utils import get_db_engine, get_schema

engine = get_db_engine()
schema = get_schema(engine)
print(schema[-1000:])
