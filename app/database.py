import urllib.parse
import pyodbc
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session

SERVER_NAME = "."  # Instance mặc định trên máy bạn
DATABASE_NAME = "SmartParking3DDB"

def get_sqlserver_url() -> str:
    drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
    # Ưu tiên ODBC Driver 18 hoặc 17
    chosen_driver = "ODBC Driver 17 for SQL Server"
    for candidate in ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server"]:
        if candidate in drivers:
            chosen_driver = candidate
            break

    conn_str = (
        f"DRIVER={{{chosen_driver}}};"
        f"SERVER={SERVER_NAME};"
        f"DATABASE={DATABASE_NAME};"
        f"Trusted_Connection=yes;"
        f"TrustServerCertificate=yes;"
    )
    params = urllib.parse.quote_plus(conn_str)
    return f"mssql+pyodbc:///?odbc_connect={params}"

DATABASE_URL = get_sqlserver_url()

# Cấu hình Engine với Connection Pool tối ưu hiệu năng
engine = create_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    future=True,
)

# Quản lý Session an toàn đa luồng bằng scoped_session (Ngày 9)
SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
ScopedSession = scoped_session(SessionFactory)

Base = declarative_base()

def get_db():
    db = ScopedSession()
    try:
        yield db
    finally:
        ScopedSession.remove()