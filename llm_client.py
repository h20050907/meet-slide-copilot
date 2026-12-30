"""Streaming LLM client supporting OpenAI, Gemini, and OpenAI-compatible APIs."""

from __future__ import annotations

import json
import os
from typing import Dict, Iterator, List, Optional
from urllib import error, request

SYSTEM_PROMPT_TEMPLATE = """You are a real-time presentation Q&A assistant.
The user is currently presenting slides online and will ask you questions they just received from the audience or instructor.

Rules:
1. Respond in the same language as the question (default: Traditional Chinese if ambiguous).
2. Keep it concise, natural, and spoken-style — easy to glance at and speak within 20-30 seconds.
3. Structure the answer as:
   - One direct 1-sentence core answer.
   - 2-3 very short bullet points with supporting facts from the slides.
4. Ground every claim in the provided slides. Mention the slide number (e.g., [Slide 4]) when relevant.
5. If the slides do not contain enough information, state that briefly and suggest a safe, honest framing.
6. Do NOT use filler intros like "Great question!" or "Sure, here is the answer:".

Loaded Slides Context:
{slides_context}
"""


def build_system_prompt(slides_context: str) -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(slides_context=slides_context)


class LLMClient:
    """Lightweight stdlib-based streaming client with zero extra SDK overhead."""

    def __init__(
        self,
        provider: str = "openai",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = 30,
    ) -> None:
        self.provider = provider.lower()
        self.timeout = timeout

        if self.provider == "openai":
            self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
            self.base_url = (
                base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
            ).rstrip("/")
            self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        elif self.provider == "openai-compat":
            self.api_key = api_key or os.getenv("OPENAI_API_KEY", "ollama")
            self.base_url = (
                base_url
                or os.getenv("OPENAI_BASE_URL", "http://localhost:11434/v1")
            ).rstrip("/")
            self.model = model or os.getenv("OPENAI_MODEL", "llama3.1")
        elif self.provider == "gemini":
            self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
            self.base_url = (
                base_url
                or "https://generativelanguage.googleapis.com/v1beta"
            ).rstrip("/")
            self.model = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        else:
            raise ValueError(
                f"Unsupported provider '{provider}'. Choose: openai, gemini, openai-compat"
            )

    def stream_answer(
        self,
        question: str,
        slides_context: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Iterator[str]:
        """Yield answer text chunks as they arrive from the API."""
        system_prompt = build_system_prompt(slides_context)
        if self.provider in {"openai", "openai-compat"}:
            yield from self._stream_openai(question, system_prompt, history or [])
        else:
            yield from self._stream_gemini(question, system_prompt, history or [])

    def _stream_openai(
        self,
        question: str,
        system_prompt: str,
        history: List[Dict[str, str]],
    ) -> Iterator[str]:
        if not self.api_key and self.provider == "openai":
            raise RuntimeError("OPENAI_API_KEY is not set.")

        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        messages.extend(history[-6:])
        messages.append({"role": "user", "content": question})

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "temperature": 0.3,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        req = request.Request(
            url=f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    delta = chunk["choices"][0].get("delta", {})
                    content = delta.get("content")
                    if content:
                        yield content
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI API error ({exc.code}): {detail}") from exc

    def _stream_gemini(
        self,
        question: str,
        system_prompt: str,
        history: List[Dict[str, str]],
    ) -> Iterator[str]:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not set.")

        contents = []
        for turn in history[-6:]:
            role = "model" if turn["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": turn["content"]}]})
        contents.append({"role": "user", "parts": [{"text": question}]})

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3},
        }
        url = (
            f"{self.base_url}/models/{self.model}:streamGenerateContent"
            f"?alt=sse&key={self.api_key}"
        )
        req = request.Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data:
                        continue
                    chunk = json.loads(data)
                    for cand in chunk.get("candidates", []):
                        for part in cand.get("content", {}).get("parts", []):
                            text = part.get("text")
                            if text:
                                yield text
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Gemini API error ({exc.code}): {detail}") from exc
