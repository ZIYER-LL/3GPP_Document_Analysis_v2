from __future__ import annotations

import json
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.analysis_job import AnalysisJob
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.services.model_client import call_answer_with_context_model
from app.services.memory.working_memory_store import WorkingMemoryStore
from app.services.qa.query_router import build_filters, detect_query_type
from app.services.retrieval.retrieval_service import (
    search_all,
    search_reports,
)


def _load_recent_context_from_db(
    db: Session,
    session_id: int | None,
    limit: int = 8,
) -> List[ChatMessage]:
    if not session_id:
        return []

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
        .all()
    )
    return list(reversed(messages))


def _build_recent_context_text_from_db(messages: List[ChatMessage]) -> str:
    lines: List[str] = []
    for msg in messages:
        role = getattr(msg, "role", "unknown")
        content = (getattr(msg, "content", "") or "").strip()
        if not content:
            continue
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _load_latest_job_focus(db: Session, session_id: int | None) -> Dict[str, Any]:
    if not session_id:
        return {}

    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session or not getattr(session, "latest_job_id", None):
        return {}

    job = db.query(AnalysisJob).filter(AnalysisJob.id == session.latest_job_id).first()
    if not job:
        return {}

    return {
        "latest_job_id": str(job.id),
        "meeting_list": job.source_meeting_name,
        "agenda_item": job.target_agenda_item,
        "task_type": job.task_type,
    }


def _load_session_working_context_from_db(db: Session, session_id: int | None) -> Dict[str, Any]:
    if not session_id:
        return {}

    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session or not session.working_context_json:
        return {}

    try:
        return json.loads(session.working_context_json)
    except Exception:
        return {}


def _search_by_type(
    query_type: str,
    question: str,
    top_k: int,
    filters: Dict[str, Any],
) -> List[Dict[str, Any]]:
    if query_type == "meeting_qa":
        return search_all(
            query=question,
            top_k=top_k,
            filters=filters,
            source_types=["meeting", "report"],
        )

    if query_type == "report_qa":
        return search_reports(
            query=question,
            top_k=top_k,
            filters=filters,
        )

    if query_type == "comparison_qa":
        return search_all(
            query=question,
            top_k=top_k,
            filters=filters,
            source_types=["document", "report"],
        )

    if query_type == "agenda_qa":
        return search_all(
            query=question,
            top_k=top_k,
            filters=filters,
            source_types=["document", "report"],
        )

    return search_all(
        query=question,
        top_k=top_k,
        filters=filters,
        source_types=["document", "report"],
    )


def _build_context_blocks(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    for idx, item in enumerate(results, start=1):
        label_parts = [
            f"[{idx}]",
            item.get("source_type") or "-",
            item.get("title") or "-",
        ]

        if item.get("tdoc_id"):
            label_parts.append(f"TDoc={item['tdoc_id']}")
        if item.get("agenda_item"):
            label_parts.append(f"Agenda={item['agenda_item']}")
        if item.get("meeting_id"):
            label_parts.append(f"Meeting={item['meeting_id']}")

        label = " | ".join(label_parts)

        blocks.append(
            {
                "label": label,
                "text": item.get("text") or "",
            }
        )
    return blocks


def _build_citations(results: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
    citations: List[Dict[str, Any]] = []
    for item in results[:limit]:
        label_parts = [
            item.get("source_type") or "-",
            item.get("title") or "-",
        ]
        if item.get("tdoc_id"):
            label_parts.append(f"TDoc={item['tdoc_id']}")
        if item.get("agenda_item"):
            label_parts.append(f"Agenda={item['agenda_item']}")

        citations.append(
            {
                "label": " | ".join(label_parts),
                "snippet": (item.get("text") or "")[:240],
            }
        )
    return citations


def _build_used_sources(results: List[Dict[str, Any]], limit: int = 8) -> List[Dict[str, Any]]:
    used = []
    seen = set()

    for item in results[:limit]:
        key = (item.get("source_type"), item.get("source_id"), item.get("source_subtype"))
        if key in seen:
            continue
        seen.add(key)

        used.append(
            {
                "source_type": item.get("source_type"),
                "source_subtype": item.get("source_subtype"),
                "source_id": item.get("source_id"),
                "title": item.get("title"),
                "tdoc_id": item.get("tdoc_id"),
                "agenda_item": item.get("agenda_item"),
                "meeting_id": item.get("meeting_id"),
            }
        )

    return used


def _build_next_working_context(
    query_type: str,
    filters: Dict[str, Any],
    latest_job_focus: Dict[str, Any],
    stored_working_context: Dict[str, Any],
) -> Dict[str, Any]:
    current_focus = dict(stored_working_context.get("current_focus") or {})

    if filters.get("agenda_item"):
        current_focus["agenda_item"] = filters["agenda_item"]
    elif latest_job_focus.get("agenda_item") and query_type in {"agenda_qa", "comparison_qa", "report_qa"}:
        current_focus["agenda_item"] = str(latest_job_focus["agenda_item"])

    if filters.get("tdoc_id"):
        current_focus["tdoc_id"] = filters["tdoc_id"]

    if filters.get("meeting_id"):
        current_focus["meeting_id"] = filters["meeting_id"]

    return {
        "current_focus": current_focus,
        "latest_job_focus": latest_job_focus,
        "query_type": query_type,
    }


class QAOrchestrator:
    def __init__(self, db: Session):
        self.db = db
        self.working_store = WorkingMemoryStore()

    def prepare(
        self,
        message: str,
        session_id: int | None = None,
        user_id: str = "default_user",
        mode: str = "auto",
        top_k: int = 6,
    ) -> Dict[str, Any]:
        # 优先读 Redis working memory
        redis_working_context = self.working_store.get(session_id) if session_id else {}
        redis_recent_context_text = (
            self.working_store.build_recent_context_text(session_id)
            if session_id
            else ""
        )

        # DB 作为兜底
        recent_messages = _load_recent_context_from_db(self.db, session_id=session_id, limit=8)
        recent_context_text_db = _build_recent_context_text_from_db(recent_messages)
        latest_job_focus = _load_latest_job_focus(self.db, session_id=session_id)
        stored_working_context_db = _load_session_working_context_from_db(self.db, session_id=session_id)

        merged_working_context = {
            "current_focus": (
                redis_working_context.get("current_focus")
                or stored_working_context_db.get("current_focus")
                or {}
            ),
            "query_type": (
                redis_working_context.get("query_type")
                or stored_working_context_db.get("query_type")
            ),
        }

        recent_context_text = redis_recent_context_text or recent_context_text_db
        query_type = detect_query_type(message, mode=mode)

        filters = build_filters(
            message=message,
            recent_context_text=recent_context_text,
            latest_job_focus=latest_job_focus,
            stored_working_context=merged_working_context,
        )

        results = _search_by_type(
            query_type=query_type,
            question=message,
            top_k=top_k,
            filters=filters,
        )

        next_working_context = _build_next_working_context(
            query_type=query_type,
            filters=filters,
            latest_job_focus=latest_job_focus,
            stored_working_context=merged_working_context,
        )

        if not results:
            return {
                "no_results": True,
                "answer": "我没有在当前知识库中检索到足够相关的内容。你可以补充更具体的 Agenda、TDoc、会议范围，或者先执行一次分析任务后再追问。",
                "query_type": query_type,
                "used_sources": [],
                "citations": [],
                "working_context": next_working_context,
                "context_blocks": [],
                "recent_context_text": recent_context_text,
            }

        return {
            "no_results": False,
            "query_type": query_type,
            "used_sources": _build_used_sources(results),
            "citations": _build_citations(results),
            "working_context": next_working_context,
            "context_blocks": _build_context_blocks(results),
            "recent_context_text": recent_context_text,
        }

    def ask(
        self,
        message: str,
        session_id: int | None = None,
        user_id: str = "default_user",
        mode: str = "auto",
        top_k: int = 6,
    ) -> Dict[str, Any]:
        prepared = self.prepare(
            message=message,
            session_id=session_id,
            user_id=user_id,
            mode=mode,
            top_k=top_k,
        )

        if prepared["no_results"]:
            return {
                "answer": prepared["answer"],
                "query_type": prepared["query_type"],
                "used_sources": prepared["used_sources"],
                "citations": prepared["citations"],
                "working_context": prepared["working_context"],
            }

        answer = call_answer_with_context_model(
            question=message,
            contexts=prepared["context_blocks"],
            memory_context=prepared["recent_context_text"],
        )

        return {
            "answer": answer,
            "query_type": prepared["query_type"],
            "used_sources": prepared["used_sources"],
            "citations": prepared["citations"],
            "working_context": prepared["working_context"],
        }