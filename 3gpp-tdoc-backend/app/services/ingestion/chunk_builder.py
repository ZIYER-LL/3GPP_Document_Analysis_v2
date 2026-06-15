from __future__ import annotations

import re
from typing import Any, Dict, List


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def split_text(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> List[str]:
    """
    一个尽量简单但稳定的分块器：
    - 优先按段落切
    - 段落太长时做滑窗切分
    """
    text = normalize_text(text)
    if not text:
        return []

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return []

    chunks: List[str] = []
    current = ""

    for paragraph in paragraphs:
        if len(paragraph) <= chunk_size:
            candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
            if len(candidate) <= chunk_size:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = paragraph
        else:
            if current:
                chunks.append(current)
                current = ""

            start = 0
            step = max(chunk_size - chunk_overlap, 1)
            while start < len(paragraph):
                end = start + chunk_size
                sub = paragraph[start:end].strip()
                if sub:
                    chunks.append(sub)
                start += step

    if current:
        chunks.append(current)

    return chunks


def build_document_chunks(document: Any, text: str) -> List[Dict[str, Any]]:
    text = normalize_text(text)
    if not text:
        return []

    raw_chunks = split_text(text=text, chunk_size=1000, chunk_overlap=200)

    results: List[Dict[str, Any]] = []
    for idx, chunk_text in enumerate(raw_chunks, start=1):
        chunk_id = f"document:{document.id}:content:{idx}"
        payload = {
            "chunk_id": chunk_id,
            "source_type": "document",
            "source_subtype": "content",
            "source_id": str(document.id),
            "title": document.title,
            "tdoc_id": document.tdoc_id,
            "agenda_item": document.agenda_item or document.agenda,
            "source": document.source,
            "contact": document.contact,
            "spec": document.spec,
            "release": document.release,
            "version": document.version,
            "text": chunk_text,
        }
        results.append(
            {
                "chunk_id": chunk_id,
                "text": chunk_text,
                "payload": payload,
            }
        )
    return results


def build_meeting_chunks(meeting: Any, segments: List[Any]) -> List[Dict[str, Any]]:
    """
    transcript 不做纯字符滑窗，而是按 segment 聚合成自然块
    """
    if not segments:
        return []

    results: List[Dict[str, Any]] = []
    current_texts: List[str] = []
    current_start_ms: int | None = None
    current_end_ms: int | None = None
    current_speakers: List[str] = []

    max_chars = 1200

    def flush(index: int):
        nonlocal current_texts, current_start_ms, current_end_ms, current_speakers

        if not current_texts:
            return None

        merged_text = "\n".join(current_texts).strip()
        chunk_id = f"meeting:{meeting.id}:transcript:{index}"
        payload = {
            "chunk_id": chunk_id,
            "source_type": "meeting",
            "source_subtype": "transcript",
            "source_id": str(meeting.id),
            "meeting_id": str(meeting.id),
            "meeting_title": meeting.title,
            "speaker_labels": list(dict.fromkeys(current_speakers)),
            "start_ms": current_start_ms,
            "end_ms": current_end_ms,
            "text": merged_text,
        }

        result = {
            "chunk_id": chunk_id,
            "text": merged_text,
            "payload": payload,
        }

        current_texts = []
        current_start_ms = None
        current_end_ms = None
        current_speakers = []
        return result

    chunk_index = 1

    for seg in segments:
        seg_text = normalize_text(getattr(seg, "text", "") or "")
        if not seg_text:
            continue

        seg_speaker = getattr(seg, "speaker_name", None) or getattr(seg, "speaker_label", None) or "Speaker"
        seg_start = getattr(seg, "start_ms", None)
        seg_end = getattr(seg, "end_ms", None)

        candidate_text = "\n".join(current_texts + [seg_text]).strip()

        if current_texts and len(candidate_text) > max_chars:
            flushed = flush(chunk_index)
            if flushed:
                results.append(flushed)
                chunk_index += 1

        if current_start_ms is None:
            current_start_ms = seg_start
        current_end_ms = seg_end
        current_speakers.append(seg_speaker)
        current_texts.append(seg_text)

    flushed = flush(chunk_index)
    if flushed:
        results.append(flushed)

    return results


def build_report_chunks(
    source_type: str,
    source_id: str,
    title: str,
    text: str,
    metadata: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    text = normalize_text(text)
    if not text:
        return []

    metadata = metadata or {}
    raw_chunks = split_text(text=text, chunk_size=1200, chunk_overlap=150)

    results: List[Dict[str, Any]] = []
    for idx, chunk_text in enumerate(raw_chunks, start=1):
        chunk_id = f"{source_type}:{source_id}:{metadata.get('source_subtype', 'report')}:{idx}"
        payload = {
            "chunk_id": chunk_id,
            "source_type": source_type,
            "source_subtype": metadata.get("source_subtype", "report"),
            "source_id": str(source_id),
            "title": title,
            "text": chunk_text,
            **metadata,
        }
        results.append(
            {
                "chunk_id": chunk_id,
                "text": chunk_text,
                "payload": payload,
            }
        )
    return results