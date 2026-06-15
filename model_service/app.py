from __future__ import annotations

import json

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from qa import answer_with_context, stream_answer_with_context
from summarizer import summarize, stream_summarize

app = FastAPI(title="3GPP Model Service")


class SummarizeRequest(BaseModel):
    metadata: dict
    text: str


class MeetingSummaryRequest(BaseModel):
    metadata: dict
    transcript: str


class CompareRequest(BaseModel):
    metadata: dict
    text: str


class QARequest(BaseModel):
    question: str
    contexts: list[dict]
    memory_context: str = ""


def _jsonl_line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False) + "\n"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/summarize")
def summarize_endpoint(req: SummarizeRequest):
    summary = summarize(req.metadata, req.text)
    return {"summary_text": summary}


@app.post("/summarize-stream")
def summarize_stream_endpoint(req: SummarizeRequest):
    def event_stream():
        full_text = ""
        try:
            for delta in stream_summarize(req.metadata, req.text):
                full_text += delta
                yield _jsonl_line({"type": "delta", "delta": delta})
            yield _jsonl_line({"type": "done", "summary_text": full_text})
        except Exception as exc:
            yield _jsonl_line({"type": "error", "error": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
    )


@app.post("/meeting-summary")
def meeting_summary_endpoint(req: MeetingSummaryRequest):
    text = req.transcript
    metadata = {"task": "meeting_summary", **req.metadata}
    summary = summarize(metadata, text)
    return {"summary_text": summary}


@app.post("/meeting-summary-stream")
def meeting_summary_stream_endpoint(req: MeetingSummaryRequest):
    def event_stream():
        full_text = ""
        try:
            metadata = {"task": "meeting_summary", **req.metadata}
            for delta in stream_summarize(metadata, req.transcript):
                full_text += delta
                yield _jsonl_line({"type": "delta", "delta": delta})
            yield _jsonl_line({"type": "done", "summary_text": full_text})
        except Exception as exc:
            yield _jsonl_line({"type": "error", "error": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
    )


@app.post("/compare")
def compare_endpoint(req: CompareRequest):
    metadata = {"task": "comparison", **req.metadata}
    summary = summarize(metadata, req.text)
    return {"summary_text": summary}


@app.post("/compare-stream")
def compare_stream_endpoint(req: CompareRequest):
    def event_stream():
        full_text = ""
        try:
            metadata = {"task": "comparison", **req.metadata}
            for delta in stream_summarize(metadata, req.text):
                full_text += delta
                yield _jsonl_line({"type": "delta", "delta": delta})
            yield _jsonl_line({"type": "done", "summary_text": full_text})
        except Exception as exc:
            yield _jsonl_line({"type": "error", "error": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
    )


@app.post("/answer-with-context")
def answer_with_context_endpoint(req: QARequest):
    answer = answer_with_context(
        question=req.question,
        contexts=req.contexts,
        memory_context=req.memory_context,
    )
    return {"answer_text": answer}


@app.post("/answer-with-context-stream")
def answer_with_context_stream_endpoint(req: QARequest):
    def event_stream():
        full_answer = ""
        try:
            for delta in stream_answer_with_context(
                question=req.question,
                contexts=req.contexts,
                memory_context=req.memory_context,
            ):
                full_answer += delta
                yield _jsonl_line({"type": "delta", "delta": delta})

            yield _jsonl_line({"type": "done", "answer_text": full_answer})
        except Exception as exc:
            yield _jsonl_line({"type": "error", "error": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
    )