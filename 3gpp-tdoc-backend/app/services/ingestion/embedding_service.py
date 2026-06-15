from __future__ import annotations

import uuid
from functools import lru_cache
from typing import Any, Dict, List

from sentence_transformers import SentenceTransformer
from sqlalchemy.orm import Session

from qdrant_client.models import (
    FieldCondition,
    Filter,
    MatchValue,
    PointIdsList,
    PointStruct,
)

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.qdrant import get_qdrant_client
from app.models.analysis_job import AnalysisJob
from app.models.document import Document
from app.models.meeting_record import MeetingRecord
from app.models.meeting_transcript_segment import MeetingTranscriptSegment
from app.services.ingestion.chunk_builder import (
    build_document_chunks,
    build_meeting_chunks,
    build_report_chunks,
)


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(settings.embedding_model)


def embed_texts(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []

    model = get_embedding_model()
    vectors = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [vector.tolist() for vector in vectors]


def _stable_point_id(raw_key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, raw_key))


def _build_filter(
    source_type: str,
    source_id: str | int,
    source_subtype: str | None = None,
) -> Filter:
    conditions = [
        FieldCondition(key="source_type", match=MatchValue(value=str(source_type))),
        FieldCondition(key="source_id", match=MatchValue(value=str(source_id))),
    ]
    if source_subtype:
        conditions.append(
            FieldCondition(key="source_subtype", match=MatchValue(value=str(source_subtype)))
        )
    return Filter(must=conditions)


def delete_source_chunks(
    source_type: str,
    source_id: str | int,
    source_subtype: str | None = None,
) -> None:
    client = get_qdrant_client()
    collection_name = settings.qdrant_collection
    scroll_filter = _build_filter(source_type, source_id, source_subtype)

    point_ids: List[str] = []
    offset = None

    while True:
        records, offset = client.scroll(
            collection_name=collection_name,
            scroll_filter=scroll_filter,
            with_payload=False,
            with_vectors=False,
            limit=256,
            offset=offset,
        )
        if not records:
            break

        point_ids.extend([record.id for record in records if record.id is not None])

        if offset is None:
            break

    if point_ids:
        client.delete(
            collection_name=collection_name,
            points_selector=PointIdsList(points=point_ids),
        )


def upsert_chunks(chunks: List[Dict[str, Any]]) -> int:
    if not chunks:
        return 0

    client = get_qdrant_client()
    collection_name = settings.qdrant_collection

    texts = [chunk["text"] for chunk in chunks]
    vectors = embed_texts(texts)

    points: List[PointStruct] = []
    for chunk, vector in zip(chunks, vectors):
        points.append(
            PointStruct(
                id=_stable_point_id(chunk["chunk_id"]),
                vector=vector,
                payload=chunk["payload"],
            )
        )

    client.upsert(
        collection_name=collection_name,
        points=points,
    )
    return len(points)


def index_document(document_id: int) -> int:
    db: Session = SessionLocal()
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            return 0

        total = 0

        # 1. 正文 chunks
        delete_source_chunks("document", document.id, "content")
        if document.content_text and str(document.content_text).strip():
            content_chunks = build_document_chunks(document, document.content_text)
            total += upsert_chunks(content_chunks)

        # 2. 文稿摘要也作为 report 索引
        delete_source_chunks("report", document.id, "document_summary")
        if document.summary_text and str(document.summary_text).strip():
            summary_chunks = build_report_chunks(
                source_type="report",
                source_id=str(document.id),
                title=document.title or f"Document {document.id} Summary",
                text=document.summary_text,
                metadata={
                    "source_subtype": "document_summary",
                    "document_id": str(document.id),
                    "tdoc_id": document.tdoc_id,
                    "agenda_item": document.agenda_item or document.agenda,
                },
            )
            total += upsert_chunks(summary_chunks)

        return total
    finally:
        db.close()


def index_meeting(meeting_id: int) -> int:
    db: Session = SessionLocal()
    try:
        meeting = db.query(MeetingRecord).filter(MeetingRecord.id == meeting_id).first()
        if not meeting:
            return 0

        delete_source_chunks("meeting", meeting.id, "transcript")

        segments = (
            db.query(MeetingTranscriptSegment)
            .filter(MeetingTranscriptSegment.meeting_record_id == meeting.id)
            .order_by(MeetingTranscriptSegment.segment_index.asc())
            .all()
        )

        meeting_chunks = build_meeting_chunks(meeting, segments)
        return upsert_chunks(meeting_chunks)
    finally:
        db.close()


def index_meeting_summary(meeting_id: int) -> int:
    db: Session = SessionLocal()
    try:
        meeting = db.query(MeetingRecord).filter(MeetingRecord.id == meeting_id).first()
        if not meeting or not meeting.summary_text:
            return 0

        delete_source_chunks("report", meeting.id, "meeting_summary")

        report_chunks = build_report_chunks(
            source_type="report",
            source_id=str(meeting.id),
            title=meeting.title or f"Meeting {meeting.id} Summary",
            text=meeting.summary_text,
            metadata={
                "source_subtype": "meeting_summary",
                "meeting_id": str(meeting.id),
            },
        )
        return upsert_chunks(report_chunks)
    finally:
        db.close()


def index_analysis_job_report(job_id: int) -> int:
    db: Session = SessionLocal()
    try:
        job = db.query(AnalysisJob).filter(AnalysisJob.id == job_id).first()
        if not job or not job.final_report_md:
            return 0

        delete_source_chunks("report", job.id, "analysis_job_report")

        report_chunks = build_report_chunks(
            source_type="report",
            source_id=str(job.id),
            title=f"Analysis Job Report #{job.id}",
            text=job.final_report_md,
            metadata={
                "source_subtype": "analysis_job_report",
                "analysis_job_id": str(job.id),
                "meeting_list": job.source_meeting_name,
                "agenda_item": job.target_agenda_item,
            },
        )
        return upsert_chunks(report_chunks)
    finally:
        db.close()