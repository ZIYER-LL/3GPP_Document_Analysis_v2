from __future__ import annotations

import re
from typing import Any, Dict


def extract_agenda_item(text: str) -> str | None:
    if not text:
        return None
    match = re.search(r"agenda\s*([0-9]+(?:\.[0-9]+)*)", text, flags=re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def extract_tdoc_id(text: str) -> str | None:
    if not text:
        return None

    patterns = [
        r"\b[A-Z]\d-\d{6,}\b",
        r"\b[A-Z]{1,4}-\d{5,}\b",
        r"\b[A-Z0-9]{1,12}_\d{5,}\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(0)
    return None


def contains_reference_language(text: str) -> bool:
    if not text:
        return False

    keywords = [
        "这篇",
        "那篇",
        "刚才",
        "上次",
        "之前",
        "这个agenda",
        "那个agenda",
        "这个文稿",
        "那个文稿",
        "这个会议",
        "那个会议",
        "继续",
        "展开讲",
        "再详细说",
        "进一步",
        "刚刚",
        "刚刚那个",
    ]
    text_lower = text.lower()
    return any(k in text or k in text_lower for k in keywords)


def detect_query_type(message: str, mode: str = "auto") -> str:
    if mode and mode != "auto":
        return mode

    q = (message or "").lower()

    if any(token in q for token in ["会议", "纪要", "转写", "发言", "录音", "transcript"]):
        return "meeting_qa"

    if any(token in q for token in ["对比", "比较", "差异", "分歧", "一致", "立场"]):
        return "comparison_qa"

    if any(token in q for token in ["报告", "总结", "summary"]):
        return "report_qa"

    if "agenda" in q:
        return "agenda_qa"

    return "document_qa"


def build_filters(
    message: str,
    recent_context_text: str,
    latest_job_focus: Dict[str, Any],
    stored_working_context: Dict[str, Any],
) -> Dict[str, Any]:
    merged = f"{message}\n{recent_context_text}"
    filters: Dict[str, Any] = {}

    explicit_agenda = extract_agenda_item(merged)
    if explicit_agenda:
        filters["agenda_item"] = explicit_agenda

    explicit_tdoc = extract_tdoc_id(merged)
    if explicit_tdoc:
        filters["tdoc_id"] = explicit_tdoc

    current_focus = stored_working_context.get("current_focus") or {}

    # 关键修复：
    # 如果用户说“刚才那个 agenda”，优先看 latest_job_focus。
    # 因为 latest_job_id 是任务创建时更新的，比 Redis 里旧 current_focus 更可靠。
    if "agenda_item" not in filters and contains_reference_language(message):
        latest_job_agenda = latest_job_focus.get("agenda_item")
        current_focus_agenda = current_focus.get("agenda_item")

        current_focus_job_id = str(current_focus.get("latest_job_id") or "")
        latest_job_id = str(latest_job_focus.get("latest_job_id") or "")

        if latest_job_agenda and (
            not current_focus_agenda
            or not current_focus_job_id
            or current_focus_job_id != latest_job_id
        ):
            filters["agenda_item"] = str(latest_job_agenda)
        elif current_focus_agenda:
            filters["agenda_item"] = str(current_focus_agenda)
        elif latest_job_agenda:
            filters["agenda_item"] = str(latest_job_agenda)

    if "tdoc_id" not in filters and contains_reference_language(message):
        if current_focus.get("tdoc_id"):
            filters["tdoc_id"] = str(current_focus["tdoc_id"])

    if "meeting_id" not in filters and contains_reference_language(message):
        if current_focus.get("meeting_id"):
            filters["meeting_id"] = str(current_focus["meeting_id"])

    print(
        "[query_router] message=",
        message,
        "filters=",
        filters,
        "latest_job_focus=",
        latest_job_focus,
        "stored_working_context=",
        stored_working_context,
    )

    return filters