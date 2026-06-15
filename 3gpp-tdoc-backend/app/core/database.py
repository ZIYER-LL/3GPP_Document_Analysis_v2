from __future__ import annotations

import importlib

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

DATABASE_URL = settings.database_url

engine_kwargs = {
    "pool_pre_ping": True,
}

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        **engine_kwargs,
    )
else:
    engine = create_engine(
        DATABASE_URL,
        **engine_kwargs,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """
    启动时导入所有模型并自动建表。
    这样你切到 PostgreSQL 后，第一次启动也能把表建起来。
    """
    model_modules = [
        "app.models.document",
        "app.models.import_job",
        "app.models.analysis_job",
        "app.models.analysis_job_item",
        "app.models.chat_session",
        "app.models.chat_message",
        "app.models.meeting_record",
        "app.models.meeting_transcript_segment",
    ]

    for module_name in model_modules:
        try:
            importlib.import_module(module_name)
        except Exception as exc:
            print(f"[init_db] failed to import {module_name}: {exc}")

    Base.metadata.create_all(bind=engine)