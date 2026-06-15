from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class QACitation(BaseModel):
    label: str
    snippet: str


class QAUsedSource(BaseModel):
    source_type: Optional[str] = None
    source_subtype: Optional[str] = None
    source_id: Optional[str] = None
    title: Optional[str] = None
    tdoc_id: Optional[str] = None
    agenda_item: Optional[str] = None
    meeting_id: Optional[str] = None


class QAAskRequest(BaseModel):
    session_id: Optional[int] = None
    user_id: str = "default_user"
    message: str = Field(..., min_length=1)
    mode: str = "auto"
    top_k: int = 6


class QAAskResponse(BaseModel):
    answer: str
    query_type: str
    used_sources: List[QAUsedSource]
    citations: List[QACitation]
    working_context: Optional[Dict[str, Any]] = None