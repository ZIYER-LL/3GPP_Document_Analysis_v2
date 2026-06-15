from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.schemas.qa import QAAskRequest, QAAskResponse
from app.services.memory.working_memory_store import WorkingMemoryStore
from app.services.model_client import stream_answer_with_context_model
from app.services.qa.qa_orchestrator import QAOrchestrator

router = APIRouter(prefix="/qa", tags=["qa"])
working_store = WorkingMemoryStore()


def _safe_json_dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _format_answer_with_citations(answer: str, citations: list[dict]) -> str:
    clean_answer = (answer or "").strip()
    if not citations:
        return clean_answer

    citation_text = "\n\n".join(
        [
            f"【来源 {index + 1}】{item.get('label', '-')}\n{item.get('snippet', '')}"
            for index, item in enumerate(citations)
        ]
    )
    return f"{clean_answer}\n\n---\n\n{citation_text}"


def _jsonl_line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False) + "\n"


@router.post("/ask", response_model=QAAskResponse)
def ask_question(req: QAAskRequest, db: Session = Depends(get_db)):
    session = None
    if req.session_id:
        session = db.query(ChatSession).filter(ChatSession.id == req.session_id).first()

    orchestrator = QAOrchestrator(db)
    result = orchestrator.ask(
        message=req.message,
        session_id=req.session_id,
        user_id=req.user_id,
        mode=req.mode,
        top_k=req.top_k,
    )

    if session and result.get("working_context") is not None:
        session.working_context_json = _safe_json_dumps(result["working_context"])
        session.updated_at = datetime.utcnow()
        session.last_message_at = datetime.utcnow()
        db.commit()

        working_store.update_context(session.id, result["working_context"])
        working_store.append_turn(
            session.id,
            role="user",
            content=req.message,
            metadata={"mode": req.mode, "top_k": req.top_k},
        )

    if session:
        db.add(
            ChatMessage(
                session_id=session.id,
                role="user",
                content=req.message,
                message_type="qa_question",
                metadata_json=_safe_json_dumps(
                    {
                        "mode": req.mode,
                        "top_k": req.top_k,
                        "working_context": result.get("working_context"),
                    }
                ),
            )
        )
        session.updated_at = datetime.utcnow()
        session.last_message_at = datetime.utcnow()
        db.commit()

    formatted_answer = _format_answer_with_citations(
        result["answer"],
        result.get("citations", []),
    )

    if session:
        db.add(
            ChatMessage(
                session_id=session.id,
                role="assistant",
                content=formatted_answer,
                message_type="qa_answer",
                metadata_json=_safe_json_dumps(
                    {
                        "raw_answer": result["answer"],
                        "query_type": result["query_type"],
                        "used_sources": result.get("used_sources", []),
                        "citations": result.get("citations", []),
                        "working_context": result.get("working_context"),
                    }
                ),
            )
        )
        session.updated_at = datetime.utcnow()
        session.last_message_at = datetime.utcnow()
        db.commit()

        working_store.append_turn(
            session.id,
            role="assistant",
            content=result["answer"],
            metadata={
                "query_type": result["query_type"],
                "used_sources": result.get("used_sources", []),
            },
        )

    return QAAskResponse(**result)


@router.post("/ask/stream")
def ask_question_stream(req: QAAskRequest, db: Session = Depends(get_db)):
    session = None
    if req.session_id:
        session = db.query(ChatSession).filter(ChatSession.id == req.session_id).first()

    orchestrator = QAOrchestrator(db)
    prepared = orchestrator.prepare(
        message=req.message,
        session_id=req.session_id,
        user_id=req.user_id,
        mode=req.mode,
        top_k=req.top_k,
    )

    if session and prepared.get("working_context") is not None:
        session.working_context_json = _safe_json_dumps(prepared["working_context"])
        session.updated_at = datetime.utcnow()
        session.last_message_at = datetime.utcnow()
        db.commit()

        working_store.update_context(session.id, prepared["working_context"])
        working_store.append_turn(
            session.id,
            role="user",
            content=req.message,
            metadata={"mode": req.mode, "top_k": req.top_k},
        )

    if session:
        db.add(
            ChatMessage(
                session_id=session.id,
                role="user",
                content=req.message,
                message_type="qa_question",
                metadata_json=_safe_json_dumps(
                    {
                        "mode": req.mode,
                        "top_k": req.top_k,
                        "working_context": prepared.get("working_context"),
                    }
                ),
            )
        )
        session.updated_at = datetime.utcnow()
        session.last_message_at = datetime.utcnow()
        db.commit()

    session_id = session.id if session else None

    def event_stream():
        full_answer = ""

        yield _jsonl_line(
            {
                "type": "meta",
                "query_type": prepared["query_type"],
                "used_sources": prepared.get("used_sources", []),
                "citations": prepared.get("citations", []),
                "working_context": prepared.get("working_context"),
            }
        )

        try:
            if prepared["no_results"]:
                full_answer = prepared["answer"]
                yield _jsonl_line({"type": "delta", "delta": full_answer})
            else:
                for event in stream_answer_with_context_model(
                    question=req.message,
                    contexts=prepared["context_blocks"],
                    memory_context=prepared["recent_context_text"],
                ):
                    if event.get("type") == "delta":
                        delta = event.get("delta", "")
                        full_answer += delta
                        yield _jsonl_line({"type": "delta", "delta": delta})
                    elif event.get("type") == "error":
                        raise RuntimeError(event.get("error", "模型流式输出失败"))

            formatted_answer = _format_answer_with_citations(
                full_answer,
                prepared.get("citations", []),
            )

            if session_id:
                persist_db = SessionLocal()
                try:
                    persist_session = (
                        persist_db.query(ChatSession)
                        .filter(ChatSession.id == session_id)
                        .first()
                    )
                    if persist_session:
                        persist_db.add(
                            ChatMessage(
                                session_id=persist_session.id,
                                role="assistant",
                                content=formatted_answer,
                                message_type="qa_answer",
                                metadata_json=_safe_json_dumps(
                                    {
                                        "raw_answer": full_answer,
                                        "query_type": prepared["query_type"],
                                        "used_sources": prepared.get("used_sources", []),
                                        "citations": prepared.get("citations", []),
                                        "working_context": prepared.get("working_context"),
                                    }
                                ),
                            )
                        )
                        persist_session.updated_at = datetime.utcnow()
                        persist_session.last_message_at = datetime.utcnow()
                        persist_db.commit()

                        working_store.append_turn(
                            persist_session.id,
                            role="assistant",
                            content=full_answer,
                            metadata={
                                "query_type": prepared["query_type"],
                                "used_sources": prepared.get("used_sources", []),
                            },
                        )
                finally:
                    persist_db.close()

            yield _jsonl_line(
                {
                    "type": "done",
                    "answer": full_answer,
                    "used_sources": prepared.get("used_sources", []),
                    "citations": prepared.get("citations", []),
                    "working_context": prepared.get("working_context"),
                }
            )
        except Exception as exc:
            yield _jsonl_line({"type": "error", "error": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
    )

@router.post("/debug-search")
def debug_search(req: QAAskRequest, db: Session = Depends(get_db)):
    orchestrator = QAOrchestrator(db)
    prepared = orchestrator.prepare(
        message=req.message,
        session_id=req.session_id,
        user_id=req.user_id,
        mode=req.mode,
        top_k=req.top_k,
    )

    return {
        "no_results": prepared.get("no_results"),
        "query_type": prepared.get("query_type"),
        "working_context": prepared.get("working_context"),
        "used_sources": prepared.get("used_sources"),
        "citations": prepared.get("citations"),
        "context_blocks": [
            {
                "label": item.get("label"),
                "text_preview": (item.get("text") or "")[:300],
            }
            for item in prepared.get("context_blocks", [])
        ],
    }