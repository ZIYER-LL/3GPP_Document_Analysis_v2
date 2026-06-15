from __future__ import annotations

import re


def normalize_agenda_item(value: str | None) -> str | None:
    if not value:
        return None

    text = str(value).strip()
    text = re.sub(r"(?i)^agenda\s*[:：]?\s*", "", text).strip()
    text = re.sub(r"^议程\s*[:：]?\s*", "", text).strip()

    match = re.search(r"([0-9]+(?:\.[0-9]+)*)", text)
    if match:
        return match.group(1)

    return text or None


def extract_agenda_item_from_prompt(prompt: str) -> str | None:
    """
    从当前用户输入中提取 agenda。
    当前输入优先级最高，不能被历史上下文覆盖。

    支持：
    - AGENDA 19.10.2
    - AGENDA19.10.2
    - agenda: 19.10.2
    - TDoc_List_Meeting_SA2#174 19.10.2
    - 帮我分析TDoc_List_Meeting_SA2#174 19.10.2
    """
    if not prompt:
        return None

    text = prompt.strip()

    patterns = [
        r"(?i)\bagenda\s*item\s*[:：]?\s*([0-9]+(?:\.[0-9]+)*)",
        r"(?i)\bagenda\s*[:：]?\s*([0-9]+(?:\.[0-9]+)*)",
        r"议程\s*[:：]?\s*([0-9]+(?:\.[0-9]+)*)",

        # TDoc_List_Meeting_SA2#174 19.10.2
        r"(?i)TDoc_List_Meeting_[A-Z0-9]+#\d+\s*(?:中|下|的)?\s*([0-9]+(?:\.[0-9]+)+)",

        # Meeting_SA2#174 19.10.2
        r"(?i)Meeting_[A-Z0-9]+#\d+\s*(?:中|下|的)?\s*([0-9]+(?:\.[0-9]+)+)",

        # SA2#174 19.10.2
        r"(?i)[A-Z0-9]+#\d+\s*(?:中|下|的)?\s*([0-9]+(?:\.[0-9]+)+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return normalize_agenda_item(match.group(1))

    # 裸 agenda 数字兜底：只接受带小数点的数字，避免把 #174 当 agenda
    dotted_numbers = re.findall(
        r"(?<![#A-Za-z0-9])([0-9]+(?:\.[0-9]+)+)(?![A-Za-z0-9])",
        text,
    )

    unique_candidates: list[str] = []
    for item in dotted_numbers:
        item = normalize_agenda_item(item)
        if item and item not in unique_candidates:
            unique_candidates.append(item)

    if len(unique_candidates) == 1:
        return unique_candidates[0]

    return None


def extract_meeting_list_from_prompt(prompt: str) -> str | None:
    if not prompt:
        return None

    text = prompt.strip()

    patterns = [
        r"(TDoc_List_Meeting_[A-Za-z0-9#_\-]+)",
        r"(Meeting_[A-Za-z0-9#_\-]+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)

    return None


def apply_explicit_prompt_overrides(
    user_prompt: str,
    parsed_task: dict,
) -> dict:
    """
    最关键的保护：
    当前输入里如果明确出现 meeting / agenda，必须覆盖历史上下文。
    """
    explicit_agenda = extract_agenda_item_from_prompt(user_prompt)
    explicit_meeting = extract_meeting_list_from_prompt(user_prompt)

    if explicit_agenda:
        old_agenda = parsed_task.get("agenda_item")
        if str(old_agenda) != explicit_agenda:
            print(
                "[agenda_parser] override agenda_item by current prompt:",
                "old=",
                old_agenda,
                "new=",
                explicit_agenda,
            )
        parsed_task["agenda_item"] = explicit_agenda

    if explicit_meeting:
        old_meeting = parsed_task.get("meeting_list")
        if str(old_meeting) != explicit_meeting:
            print(
                "[agenda_parser] override meeting_list by current prompt:",
                "old=",
                old_meeting,
                "new=",
                explicit_meeting,
            )
        parsed_task["meeting_list"] = explicit_meeting

    return parsed_task