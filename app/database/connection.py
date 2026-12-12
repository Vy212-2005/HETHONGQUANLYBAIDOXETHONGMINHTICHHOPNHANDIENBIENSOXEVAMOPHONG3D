"""
app/database/connection.py
------------------------------------------------------------------------------
Khởi tạo SQLAlchemy Engine, SessionLocal và Dependency `get_db()` cho FastAPI.

LUỒNG DỮ LIỆU:
    API Endpoint -> Depends(get_db) -> SessionLocal() -> SQLite / PostgreSQL
    Sau khi xử lý xong request -> tự động đóng session (chống rò rỉ kết nối).
"""

from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Lớp cơ sở cho tất cả các bảng ORM."""
    pass


# Với SQLite cần check_same_thread=False để FastAPI async/threadpool truy cập an toàn
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False,
    future=True,
)


# Bật kiểm tra khóa ngoại (FOREIGN KEY) bắt buộc trên SQLite
if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI Dependency cung cấp DB Session theo vòng đời từng HTTP request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Tạo toàn bộ 9 bảng trong Database nếu chưa tồn tại."""
    # Import models để SQLAlchemy đăng ký đầy đủ metadata trước khi create_all
    from app.database import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
