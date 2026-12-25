import ssl

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from . import config

connect_args = {}
if config.DB_SSL:
    ssl_ctx = ssl.create_default_context()
    if config.DB_SSL_CA:
        ssl_ctx.load_verify_locations(config.DB_SSL_CA)
    connect_args["ssl"] = ssl_ctx

engine = create_engine(
    URL.create("mysql+pymysql", username=config.DB_USER, password=config.DB_PASSWORD,
               host=config.DB_HOST, port=config.DB_PORT, database=config.DB_NAME,
               query={"charset": "utf8mb4"}),
    pool_pre_ping=True,
    connect_args=connect_args,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
