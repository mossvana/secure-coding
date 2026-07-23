import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./market.db")

# check_same_thread=False: FastAPI의 여러 스레드에서 동일 연결 사용 허용
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

# SQLite는 외래 키 제약을 기본적으로 검사하지 않으므로
# 연결이 생성될 때마다 명시적으로 활성화한다
@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_conn, conn_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()