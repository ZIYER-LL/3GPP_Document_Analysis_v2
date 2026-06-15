from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List

from app.core.config import settings
from app.core.redis import get_redis_client


def _utc_now_iso() -> str:
    return datetime.utcnow().isoformat()


class WorkingMemoryStore:
    def __init__(self):
        self.redis = get_redis_client()
        self.prefix = settings.redis_prefix
        self.ttl_seconds = settings.working_memory_ttl_seconds
        self.max_turns = settings.working_memory_max_turns

    def _key(self, session_id: int | str) -> str:
        return f"{self.prefix}:working_memory:{session_id}"

    def get(self, session_id: int | str) -> Dict[str, Any]:
        raw = self.redis.get(self._key(session_id))
        if not raw:
            return {
                "current_focus": {},
                "recent_turns": [],
                "query_type": None,
                "updated_at": None,
            }

        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return {
                    "current_focus": data.get("current_focus") or {},
                    "recent_turns": data.get("recent_turns") or [],
                    "query_type": data.get("query_type"),
                    "updated_at": data.get("updated_at"),
                }
        except Exception:
            pass

        return {
            "current_focus": {},
            "recent_turns": [],
            "query_type": None,
            "updated_at": None,
        }

    def save(self, session_id: int | str, data: Dict[str, Any]) -> None:
        payload = {
            "current_focus": data.get("current_focus") or {},
            "recent_turns": data.get("recent_turns") or [],
            "query_type": data.get("query_type"),
            "updated_at": _utc_now_iso(),
        }
        self.redis.set(self._key(session_id), json.dumps(payload, ensure_ascii=False))
        self.redis.expire(self._key(session_id), self.ttl_seconds)

    def update_context(
        self,
        session_id: int | str,
        working_context: Dict[str, Any],
    ) -> Dict[str, Any]:
        current = self.get(session_id)

        next_data = {
            "current_focus": working_context.get("current_focus")
            or current.get("current_focus")
            or {},
            "recent_turns": current.get("recent_turns") or [],
            "query_type": working_context.get("query_type")
            or current.get("query_type"),
        }

        self.save(session_id, next_data)
        return next_data

    def append_turn(
        self,
        session_id: int | str,
        role: str,
        content: str,
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        current = self.get(session_id)
        turns: List[Dict[str, Any]] = list(current.get("recent_turns") or [])
        turns.append(
            {
                "role": role,
                "content": content,
                "metadata": metadata or {},
                "created_at": _utc_now_iso(),
            }
        )
        turns = turns[-self.max_turns :]

        next_data = {
            "current_focus": current.get("current_focus") or {},
            "recent_turns": turns,
            "query_type": current.get("query_type"),
        }
        self.save(session_id, next_data)
        return next_data

    def build_recent_context_text(self, session_id: int | str) -> str:
        data = self.get(session_id)
        turns = data.get("recent_turns") or []
        lines: List[str] = []

        for turn in turns:
            role = turn.get("role") or "unknown"
            content = (turn.get("content") or "").strip()
            if not content:
                continue
            lines.append(f"{role}: {content}")

        return "\n".join(lines)

    def clear(self, session_id: int | str) -> None:
        self.redis.delete(self._key(session_id))