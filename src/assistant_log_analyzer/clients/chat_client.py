from __future__ import annotations

import logging
from typing import Any

import httpx

from ..config import Settings

logger = logging.getLogger(__name__)


class ChatClient:
    def __init__(self, settings: Settings):
        self._settings = settings

    def complete(self, system_prompt: str, user_content: str, max_tokens: int = 256, temperature: float = 0.0) -> str:
        headers = {"Content-Type": "application/json"}
        if self._settings.llm_api_key:
            headers["Authorization"] = f"Bearer {self._settings.llm_api_key}"

        payload: dict[str, Any] = {
            "model": self._settings.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        with httpx.Client(timeout=self._settings.llm_timeout_seconds) as client:
            response = client.post(self._settings.llm_api_url, json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()

        try:
            return body["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as error:
            logger.exception("Unexpected LLM response format")
            raise RuntimeError("Unexpected LLM response format") from error
