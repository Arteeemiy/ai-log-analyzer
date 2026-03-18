from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..clients.chat_client import ChatClient
from ..config import Settings

ANSWER_PROMPT = """
Ты — инструмент для анализа логов технической поддержки.

Вход: полный диалог в рамках одной сессии. Реплики имеют роли USER и ASSISTANT.

Определи, был ли со стороны ассистента хотя бы один корректный ответ или реакция.
Верни только одно слово: answered или not_answered.
""".strip()

CORRECTNESS_PROMPT = """
Ты — строгий валидатор качества работы ассистента.

Вход:
- DIALOG_TURNS: весь диалог в виде TURN блоков
- REFERENCES: выдержки из базы знаний

Поставь единую оценку по всему диалогу и верни строго JSON:
{
  "score": 1,
  "fail_flag": false,
  "fail_type": "none",
  "used_answer_ids": [],
  "reason": "коротко"
}
""".strip()

TOPIC_PROMPT_TEMPLATE = """
Ты классификатор тематики запросов пользователей в поддержку.
Верни строго JSON без лишнего текста.
Формат: {"topic":"<одна из тем>", "confidence":0.0, "reason":"кратко"}

Темы:
{topics}
""".strip()

PLACEHOLDER_PATTERNS = [r"^\s*$", r"^\.+\s*$", r"^n/?a\s*$", r"^нет ответа\s*$"]


@dataclass
class ResponseCheckResult:
    verdict: str
    method: str
    raw: str | None = None


@dataclass
class TopicResult:
    topic: str
    confidence: float
    reason: str
    raw: str


@dataclass
class JudgeResult:
    score: float
    reason: str
    raw: str


class QualityService:
    def __init__(self, settings: Settings, chat_client: ChatClient | None = None):
        self._settings = settings
        self._chat_client = chat_client

    def _extract_assistant_text(self, transcript: str) -> str:
        lines = [line.strip() for line in (transcript or "").splitlines() if line.strip()]
        assistant_lines: list[str] = []
        for line in lines:
            if re.search(r"\bASSISTANT\s*:", line, flags=re.IGNORECASE):
                parts = re.split(r"\bASSISTANT\s*:\s*", line, maxsplit=1, flags=re.IGNORECASE)
                assistant_lines.append(parts[1].strip() if len(parts) == 2 else line.strip())
        return "\n".join([item for item in assistant_lines if item])

    def rule_check(self, transcript: str) -> ResponseCheckResult:
        assistant_text = self._extract_assistant_text(transcript).strip()
        if len(assistant_text) < self._settings.min_meaningful_chars:
            return ResponseCheckResult(verdict="not_answered", method="rule")

        for message in [item.strip() for item in assistant_text.splitlines() if item.strip()]:
            if len(message) < self._settings.min_meaningful_chars:
                continue
            if any(re.match(pattern, message, flags=re.IGNORECASE) for pattern in PLACEHOLDER_PATTERNS):
                continue
            return ResponseCheckResult(verdict="answered", method="rule")
        return ResponseCheckResult(verdict="not_answered", method="rule")

    def check_answered(self, transcript: str) -> ResponseCheckResult:
        if not self._settings.use_llm or self._chat_client is None:
            return self.rule_check(transcript)
        try:
            raw = self._chat_client.complete(
                system_prompt=ANSWER_PROMPT,
                user_content=f"Полный диалог:\n{transcript}",
                max_tokens=8,
                temperature=0.0,
            ).strip().lower()
            verdict = "answered" if raw.startswith("answered") else "not_answered"
            return ResponseCheckResult(verdict=verdict, method="llm", raw=raw)
        except Exception as error:
            fallback = self.rule_check(transcript)
            fallback.raw = f"llm_error: {error}"
            return fallback

    def classify_topic(self, text: str, topics: list[str]) -> TopicResult:
        if not self._settings.enable_topic_classification or self._chat_client is None:
            return TopicResult(topic="UNSURE", confidence=0.0, reason="disabled", raw="")
        prompt = TOPIC_PROMPT_TEMPLATE.format(topics="\n".join(f"- {topic}" for topic in topics))
        raw = self._chat_client.complete(prompt, text, max_tokens=96, temperature=0.0)
        match = re.search(r"\{.*\}", raw, flags=re.S)
        if not match:
            return TopicResult(topic="UNSURE", confidence=0.0, reason="no_json", raw=raw[:500])
        try:
            payload = json.loads(match.group(0))
            return TopicResult(
                topic=str(payload.get("topic") or "UNSURE"),
                confidence=float(payload.get("confidence") or 0.0),
                reason=str(payload.get("reason") or "").strip(),
                raw=match.group(0),
            )
        except Exception:
            return TopicResult(topic="UNSURE", confidence=0.0, reason="json_parse_error", raw=raw[:500])

    def judge_correctness(self, dialog_turns: str, references: str) -> JudgeResult:
        if not self._settings.enable_correctness_check or self._chat_client is None:
            return JudgeResult(score=0.0, reason="disabled", raw="")
        raw = self._chat_client.complete(
            CORRECTNESS_PROMPT,
            f"DIALOG_TURNS:\n{dialog_turns}\n\nREFERENCES:\n{references}",
            max_tokens=256,
            temperature=0.0,
        )
        try:
            payload = json.loads(re.search(r"\{.*\}", raw, flags=re.S).group(0))
            return JudgeResult(score=float(payload.get("score") or 0.0), reason=str(payload.get("reason") or ""), raw=raw)
        except Exception:
            return JudgeResult(score=1.0, reason="judge_parse_error", raw=raw)
