import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BASE_DIR.parent
DEFAULT_DB = (BASE_DIR / "campusprep.db").resolve()

def _database_url() -> str:
    configured = os.getenv("DATABASE_URL")
    if not configured:
        return f"sqlite:///{DEFAULT_DB.as_posix()}"
    if configured.startswith("sqlite:///"):
        raw_path = configured[len("sqlite:///"):]
        if raw_path == ":memory:":
            return configured
        path = Path(raw_path)
        if not path.is_absolute():
            # SQLite URLs in env files are resolved relative to the backend config,
            # regardless of the process' current working directory.
            path = (BASE_DIR / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{path.as_posix()}"
    return configured

DATABASE_URL = _database_url()
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine_options = {"connect_args": connect_args}
if DATABASE_URL.startswith("sqlite"):
    if ":memory:" not in DATABASE_URL:
        engine_options["pool_pre_ping"] = True
else:
    engine_options["pool_pre_ping"] = True
    engine_options["pool_recycle"] = 300
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
