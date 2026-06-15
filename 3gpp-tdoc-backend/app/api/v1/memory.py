from __future__ import annotations

import json
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.chat_session import ChatSession
from app.services.memory.working_memory_store import WorkingMemoryStore

router = APIRouter(prefix="/memory", tags=["memory"])


def _safe_json_loads(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


@router.get("/sessions/{session_id}")
def get_session_memory(session_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()

    db_memory = {}
    if session:
        db_memory = _safe_json_loads(session.working_context_json, {})

    redis_memory = {}
    redis_available = False

    try:
        store = WorkingMemoryStore()
        redis_memory = store.get(session_id)
        redis_available = True
    except Exception as exc:
        redis_memory = {
            "error": str(exc),
        }

    current_focus = (
        redis_memory.get("current_focus")
        or db_memory.get("current_focus")
        or {}
    )

    recent_turns = redis_memory.get("recent_turns") or []

    return {
        "session_id": session_id,
        "redis_available": redis_available,
        "current_focus": current_focus,
        "query_type": redis_memory.get("query_type") or db_memory.get("query_type"),
        "latest_job_focus": db_memory.get("latest_job_focus") or {},
        "recent_turns": recent_turns,
        "db_memory": db_memory,
        "redis_memory": redis_memory,
    }