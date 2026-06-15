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


def build_qa_prompt(question: str, contexts: list[dict], memory_context: str = "") -> str:
    context_lines = []
    for item in contexts:
        label = item.get("label") or "source"
        text = item.get("text") or ""
        context_lines.append(f"{label}\n{text}")

    joined_context = "\n\n".join(context_lines)

    prompt = f"""
你是一名面向 3GPP 文稿与会议内容的问答助手。请严格基于给定上下文回答问题。

要求：
1. 只依据提供的上下文回答，不要编造
2. 如果上下文不足，请明确说“当前检索结果不足以支持完整回答”
3. 优先用中文回答
4. 尽量给出清晰结论，并指出差异点或重点
5. 不要输出“根据提供的上下文”这种模板化废话
6. 如果问题涉及多个来源，尽量说明不同来源之间的差异
7. 输出只要答案正文

最近会话上下文：
{memory_context or "无"}

用户问题：
{question}

检索上下文：
{joined_context}
""".strip()

    return prompt


def answer_with_context(question: str, contexts: list[dict], memory_context: str = "") -> str:
    model, tokenizer = get_local_llm()
    prompt = build_qa_prompt(question, contexts, memory_context)

    messages = [
        {
            "role": "system",
            "content": "你是一个企业级知识问答助手，擅长基于检索上下文做严格、可靠、可落地的回答。",
        },
        {
            "role": "user",
            "content": prompt,
        },
    ]

    text_input = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    model_inputs = tokenizer([text_input], return_tensors="pt").to(model.device)
    max_new_tokens = int(os.getenv("LLM_QA_MAX_NEW_TOKENS", "600"))

    with torch.no_grad():
        generated_ids = model.generate(
            **model_inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
        )

    output_ids = generated_ids[0][len(model_inputs.input_ids[0]):]
    content = tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    return content


def stream_answer_with_context(
    question: str,
    contexts: list[dict],
    memory_context: str = "",
) -> Generator[str, None, None]:
    model, tokenizer = get_local_llm()
    prompt = build_qa_prompt(question, contexts, memory_context)

    messages = [
        {
            "role": "system",
            "content": "你是一个企业级知识问答助手，擅长基于检索上下文做严格、可靠、可落地的回答。",
        },
        {
            "role": "user",
            "content": prompt,
        },
    ]

    text_input = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    model_inputs = tokenizer([text_input], return_tensors="pt").to(model.device)
    max_new_tokens = int(os.getenv("LLM_QA_MAX_NEW_TOKENS", "600"))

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