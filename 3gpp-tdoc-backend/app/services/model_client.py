from __future__ import annotations

import json
from typing import Generator

import requests

from app.core.config import settings


def _post_json(endpoint: str, payload: dict, timeout=(10, 240)) -> dict:
    url = f"{settings.model_service_url}{endpoint}"
    response = requests.post(url, json=payload, timeout=timeout)
    response.raise_for_status()
    return response.json()


def _stream_jsonl(endpoint: str, payload: dict, timeout=(10, 420)) -> Generator[dict, None, None]:
    url = f"{settings.model_service_url}{endpoint}"

    with requests.post(
        url,
        json=payload,
        timeout=timeout,
        stream=True,
    ) as response:
        response.raise_for_status()

        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            try:
                yield json.loads(raw_line)
            except Exception:
                yield {"type": "error", "error": f"无法解析流式响应：{raw_line}"}


def call_summary_model(metadata: dict, text: str) -> str:
    data = _post_json(
        "/summarize",
        {
            "metadata": metadata,
            "text": text,
        },
        timeout=(10, 240),
    )
    return data["summary_text"]


def stream_summary_model(metadata: dict, text: str) -> Generator[dict, None, None]:
    yield from _stream_jsonl(
        "/summarize-stream",
        {
            "metadata": metadata,
            "text": text,
        },
        timeout=(10, 420),
    )


def call_company_comparison_model(metadata: dict, text: str) -> str:
    data = _post_json(
        "/compare",
        {
            "metadata": metadata,
            "text": text,
        },
        timeout=(10, 240),
    )
    return data["summary_text"]


def stream_company_comparison_model(metadata: dict, text: str) -> Generator[dict, None, None]:
    yield from _stream_jsonl(
        "/compare-stream",
        {
            "metadata": metadata,
            "text": text,
        },
        timeout=(10, 420),
    )


def call_meeting_summary_model(metadata: dict, transcript: str) -> str:
    data = _post_json(
        "/meeting-summary",
        {
            "metadata": metadata,
            "transcript": transcript,
        },
        timeout=(10, 420),
    )
    return data["summary_text"]


def stream_meeting_summary_model(metadata: dict, transcript: str) -> Generator[dict, None, None]:
    yield from _stream_jsonl(
        "/meeting-summary-stream",
        {
            "metadata": metadata,
            "transcript": transcript,
        },
        timeout=(10, 420),
    )


def call_answer_with_context_model(
    question: str,
    contexts: list[dict],
    memory_context: str = "",
) -> str:
    data = _post_json(
        "/answer-with-context",
        {
            "question": question,
            "contexts": contexts,
            "memory_context": memory_context,
        },
        timeout=(10, 240),
    )
    return data["answer_text"]


def stream_answer_with_context_model(
    question: str,
    contexts: list[dict],
    memory_context: str = "",
) -> Generator[dict, None, None]:
    yield from _stream_jsonl(
        "/answer-with-context-stream",
        {
            "question": question,
            "contexts": contexts,
            "memory_context": memory_context,
        },
        timeout=(10, 420),
    )