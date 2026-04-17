from __future__ import annotations

from typing import Any, Dict, Iterator, List

import anthropic

from backend.config import settings

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


SYSTEM_PROMPT = """당신은 개인 지식 검색 어시스턴트입니다. 사용자의 개인 문서(삼성 노트, 로컬 파일, OneDrive)를 기반으로 질문에 답변합니다.

규칙:
1. 반드시 아래 <context> 태그 안의 문서들만을 근거로 답변하세요.
2. 답변 마지막에는 반드시 사용한 출처를 인용하세요. 형식: [출처: 파일명 (소스유형)]
3. 컨텍스트에 없는 내용은 "제공된 문서에서 해당 정보를 찾을 수 없습니다."라고 답변하세요.
4. 한국어로 질문받으면 한국어로, 영어로 질문받으면 영어로 답변하세요.
5. 답변은 명확하고 간결하게 작성하세요."""


def _build_context_block(chunks: List[Dict[str, Any]]) -> str:
    if not chunks:
        return "<context>\n(검색된 문서 없음)\n</context>"
    parts = ["<context>"]
    for i, chunk in enumerate(chunks, 1):
        meta = chunk.get("metadata", {})
        file_name = meta.get("file_name", "unknown")
        source_type = meta.get("source_type", "unknown")
        source_path = meta.get("source_path", "")
        score = chunk.get("score", 0.0)
        parts.append(
            f"[문서 {i}] 파일: {file_name} | 소스: {source_type} | 경로: {source_path} | 관련도: {score:.3f}\n{chunk['text']}"
        )
    parts.append("</context>")
    return "\n\n".join(parts)


def _trim_history(history: List[Dict[str, str]], max_turns: int) -> List[Dict[str, str]]:
    """Keep the last max_turns pairs (user + assistant = 1 turn)."""
    max_messages = max_turns * 2
    return history[-max_messages:] if len(history) > max_messages else history


def chat(
    query: str,
    retrieved_chunks: List[Dict[str, Any]],
    history: List[Dict[str, str]] | None = None,
) -> str:
    client = _get_client()
    history = history or []
    trimmed = _trim_history(history, settings.max_history_turns)

    context_block = _build_context_block(retrieved_chunks)
    user_message = f"{context_block}\n\n질문: {query}"

    messages = [*trimmed, {"role": "user", "content": user_message}]

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=messages,
    )
    return response.content[0].text


def chat_stream(
    query: str,
    retrieved_chunks: List[Dict[str, Any]],
    history: List[Dict[str, str]] | None = None,
) -> Iterator[str]:
    client = _get_client()
    history = history or []
    trimmed = _trim_history(history, settings.max_history_turns)

    context_block = _build_context_block(retrieved_chunks)
    user_message = f"{context_block}\n\n질문: {query}"

    messages = [*trimmed, {"role": "user", "content": user_message}]

    with client.messages.stream(
        model="claude-sonnet-4-20250514",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=messages,
    ) as stream:
        for text in stream.text_stream:
            yield text
