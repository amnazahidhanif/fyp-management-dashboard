from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from . import config

engine = create_engine(
    URL.create("mysql+pymysql", username=config.DB_USER, password=config.DB_PASSWORD,
               host=config.DB_HOST, port=config.DB_PORT, database=config.DB_NAME,
               query={"charset": "utf8mb4"}),
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
