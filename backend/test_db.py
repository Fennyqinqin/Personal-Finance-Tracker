from sqlalchemy import create_engine, text
from config import build_db_url

engine = create_engine(build_db_url())
with engine.connect() as conn:
    print(conn.execute(text("SELECT DB_NAME()")).scalar())