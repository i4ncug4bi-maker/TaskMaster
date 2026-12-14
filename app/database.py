from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import DATABASE_URL

# Accept the URL supplied by common PostgreSQL hosting providers.
database_url = DATABASE_URL
for prefix in ("postgres://", "postgresql://"):
    if database_url.startswith(prefix):
        database_url = database_url.replace(prefix, "postgresql+psycopg://", 1)
        break

is_sqlite = database_url.startswith("sqlite")
engine = create_engine(
    database_url,
    connect_args={"check_same_thread": False} if is_sqlite else {},
    pool_pre_ping=True,
)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
