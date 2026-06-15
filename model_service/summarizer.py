from __future__ import annotations

import os
import threading
from typing import Generator

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer

_model = None
_tokenizer = None
_model_lock = threading.Lock()


def get_model_name() -> str:
    return os.getenv("LLM_MODEL", "Qwen/Qwen3-4B-Instruct-2507")


def get_local_llm():
    global _model, _tokenizer

    if _model is not None and _tokenizer is not None:
        return _model, _tokenizer

    with _model_lock:
        if _model is None or _tokenizer is None:
            model_name = get_model_name()
            _tokenizer = AutoTokenizer.from_pretrained(model_name)
            _model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype="auto",
                device_map="auto",
            )

    return _model, _tokenizer


def _get_task_name(metadata: dict) -> str:
    task = (metadata or {}).get("task")
    if task:
        return str(task)
    return "summary"


def _get_max_new_tokens(task: str) -> int:
    if task == "comparison":
        return int(os.getenv("LLM_COMPARE_MAX_NEW_TOKENS", "900"))
    if task == "meeting_summary":
        return int(os.getenv("LLM_MEETING_MAX_NEW_TOKENS", "900"))
    return int(os.getenv("LLM_MAX_NEW_TOKENS", "500"))


def build_prompt(metadata: dict, text: str) -> str:
    task = _get_task_name(metadata)
    trimmed_text = (text or "")[:20000]

    if task == "comparison":
        return f"""
请你作为一名熟悉 3GPP 讨论文稿风格的分析助手，对下面提供的多篇文稿摘要进行比较分析。

要求：
1. 用中文输出
2. 明确总结不同来源/公司之间的主要观点差异
3. 说明共识点、分歧点、潜在冲突点
4. 如果某些观点是互补关系，也请指出
5. 输出结构尽量清晰，适合直接作为对比分析报告正文
6. 不要编造，不要脱离输入内容

元数据：
- Meeting List: {metadata.get("meeting_list") or ""}
- Agenda Item: {metadata.get("agenda_item") or ""}
- Comparison Focus: {metadata.get("comparison_focus") or "company_position_diff"}

输入内容：
{trimmed_text}
""".strip()

    if task == "meeting_summary":
        return f"""
请你作为一名会议纪要助手，基于下面的会议转写内容生成一份中文会议纪要。

要求：
1. 用中文输出
2. 尽量提炼会议背景、讨论重点、关键结论
3. 如果可以识别出 action item / follow-up，也请单独列出
4. 不要逐句复述 transcript，要做归纳总结
5. 输出适合直接作为会议纪要正文

元数据：
- 标题: {metadata.get("title") or ""}
- 语言: {metadata.get("language") or ""}
- 时长(秒): {metadata.get("duration_seconds") or ""}

Transcript:
{trimmed_text}
""".strip()

    return f"""
请你作为一名熟悉 3GPP 文稿风格的分析助手，阅读下面的文稿信息与正文，并生成一段中文摘要。

要求：
1. 用中文输出
2. 摘要尽量准确、简洁、专业
3. 说明这篇文稿主要讨论什么、提出了什么、可能影响什么
4. 避免空话，不要逐句重复标题
5. 如果信息不足，只基于已有内容谨慎概括，不要编造
6. 输出可直接用于分析报告正文

文稿元数据：
- TDoc: {metadata.get("tdoc_id") or ""}
- 标题: {metadata.get("title") or ""}
- 来源: {metadata.get("source") or ""}
- Agenda Item: {metadata.get("agenda_item") or ""}
- Spec: {metadata.get("spec") or ""}
- Release: {metadata.get("release") or ""}

正文：
{trimmed_text}
""".strip()


def _build_messages(metadata: dict, text: str):
    task = _get_task_name(metadata)

    if task == "comparison":
        system_prompt = "你是一个3GPP多文稿对比分析助手，擅长比较不同来源的观点差异并形成结构化中文报告。"
    elif task == "meeting_summary":
        system_prompt = "你是一个会议纪要助手，擅长把会议转写内容整理成中文会议纪要。"
    else:
        system_prompt = "你是一个3GPP行业文稿分析助手，擅长把技术文稿概括成简洁、准确、专业的中文摘要。"

    prompt = build_prompt(metadata, text)

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]


def summarize(metadata: dict, text: str) -> str:
    model, tokenizer = get_local_llm()

    messages = _build_messages(metadata, text)
    text_input = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    model_inputs = tokenizer([text_input], return_tensors="pt").to(model.device)
    max_new_tokens = _get_max_new_tokens(_get_task_name(metadata))

    with torch.no_grad():
        generated_ids = model.generate(
            **model_inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
        )

    output_ids = generated_ids[0][len(model_inputs.input_ids[0]):]
    content = tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    return content


def stream_summarize(metadata: dict, text: str) -> Generator[str, None, None]:
    model, tokenizer = get_local_llm()

    messages = _build_messages(metadata, text)
    text_input = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    model_inputs = tokenizer([text_input], return_tensors="pt").to(model.device)
    max_new_tokens = _get_max_new_tokens(_get_task_name(metadata))

    streamer = TextIteratorStreamer(
        tokenizer,
        skip_prompt=True,
        skip_special_tokens=True,
    )

    generation_kwargs = dict(
        **model_inputs,
        max_new_tokens=max_new_tokens,
        do_sample=False,
        streamer=streamer,
    )

    thread = threading.Thread(
        target=model.generate,
        kwargs=generation_kwargs,
    )
    thread.start()

    for new_text in streamer:
        if new_text:
            yield new_text

    thread.join()