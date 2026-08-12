from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db.models import Base

_PROJECT_ROOT = settings.project_root


def _resolve_database_url(database_url: str) -> str:
    if database_url.startswith("sqlite:///./"):
        rel = database_url.replace("sqlite:///./", "", 1)
        abs_path = _PROJECT_ROOT / rel
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{abs_path.as_posix()}"
    return database_url


_db_url = _resolve_database_url(settings.database_url)

connect_args = {"check_same_thread": False} if _db_url.startswith("sqlite") else {}
engine = create_engine(_db_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    video_path = Path(settings.video_storage_path)
    if not video_path.is_absolute():
        video_path = _PROJECT_ROOT / settings.video_storage_path
    video_path.mkdir(parents=True, exist_ok=True)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
