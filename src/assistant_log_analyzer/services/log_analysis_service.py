from __future__ import annotations

import hashlib
import logging
import re

import pandas as pd

from ..config import Settings
from ..domain.models import DialogTurn
from .quality_service import QualityService
from .retrieval_service import RetrievalService
from .session_service import SessionService
from .spreadsheet_service import SpreadsheetService

logger = logging.getLogger(__name__)

TOPICS = ["Навигация", "Вопросы УК", "Вопросы ТП", "Общие вопросы", "UNSURE"]

_RE_TECH_EVENT = re.compile(
    r"(обновил\s+заявк|создал\s+заявк|статус\s*[:\-]|новый\s+тип\s*[:\-])",
    flags=re.IGNORECASE,
)
_RE_TICKET_FLOW = re.compile(
    r"(заявк\s*№|заявка\s+создан|сообщение\s+отправлен|передал\w*\s+в\s+техподдержк|оператор\s+тп|сотрудник\s+тп)",
    flags=re.IGNORECASE,
)
_RE_CONTACTS = re.compile(
    r"(контакт|телефон|номер\s+телефон|как\s+связат|служб\w*\s+поддержк)",
    flags=re.IGNORECASE,
)
_RE_TICKET_CREATED = re.compile(r"заявка\s+создана", re.IGNORECASE)
_RE_FEEDBACK_POS = re.compile(r"ответ\s+помог", re.IGNORECASE)
_RE_FEEDBACK_NEG = re.compile(r"ответ\s+не\s+помог", re.IGNORECASE)


class LogAnalysisService:
    def __init__(
        self,
        settings: Settings,
        spreadsheet_service: SpreadsheetService,
        session_service: SessionService,
        quality_service: QualityService,
        retrieval_service: RetrievalService | None = None,
    ):
        self._settings = settings
        self._spreadsheet_service = spreadsheet_service
        self._session_service = session_service
        self._quality_service = quality_service
        self._retrieval_service = retrieval_service

    def analyze(self, workbook_bytes: bytes, sheet: str | None = None) -> bytes:
        raw_df = self._spreadsheet_service.read_workbook(workbook_bytes, sheet=sheet)
        messages_df = self._spreadsheet_service.normalize_messages(raw_df)
        messages_df = self._session_service.add_thread_ids(messages_df, self._settings.thread_gap_minutes)
        requests_df = self._build_requests_table(messages_df)
        summary_df = self._build_summary(requests_df)
        return self._spreadsheet_service.to_excel_bytes(
            {"messages": messages_df, "requests": requests_df, "summary": summary_df}
        )

    def _format_transcript(self, df: pd.DataFrame) -> str:
        lines: list[str] = []
        for _, row in df.sort_values("ts", kind="mergesort").iterrows():
            timestamp = row["ts"].isoformat() if pd.notna(row["ts"]) else "unknown_ts"
            lines.append(f"[{timestamp}] {row['speaker']}: {row['text']}")
        return "\n".join(lines)

    def _build_turns_from_thread(self, df: pd.DataFrame) -> list[DialogTurn]:
        turns: list[DialogTurn] = []
        current_user = ""
        current_assistant_parts: list[str] = []
        turn_idx = 0

        for _, row in df.sort_values("ts", kind="mergesort").iterrows():
            speaker = str(row["speaker"])
            text = str(row["text"] or "").strip()
            if speaker == "USER":
                if current_user or current_assistant_parts:
                    turns.append(DialogTurn(turn_idx=turn_idx, user_text=current_user, assistant_text="\n".join(current_assistant_parts).strip()))
                    turn_idx += 1
                current_user = text
                current_assistant_parts = []
            elif speaker == "ASSISTANT":
                current_assistant_parts.append(text)

        if current_user or current_assistant_parts:
            turns.append(DialogTurn(turn_idx=turn_idx, user_text=current_user, assistant_text="\n".join(current_assistant_parts).strip()))
        return turns

    def _format_turns_for_judge(self, turns: list[DialogTurn], max_total_chars: int = 12000) -> str:
        blocks: list[str] = []
        total_chars = 0
        for turn in turns:
            block = f"TURN {turn.turn_idx}:\nUSER: {turn.user_text}\nASSISTANT: {turn.assistant_text}"
            blocks.append(block)
            total_chars += len(block) + 2
            if total_chars >= max_total_chars:
                break
        return "\n\n".join(blocks).strip()

    def _auto_ok_flags(self, transcript: str) -> dict[str, str | bool]:
        if _RE_TECH_EVENT.search(transcript):
            return {"auto_ok": True, "auto_ok_type": "tech_event", "auto_ok_reason": "Technical system message is treated as valid."}
        if _RE_TICKET_FLOW.search(transcript):
            return {"auto_ok": True, "auto_ok_type": "ticket_flow", "auto_ok_reason": "Ticket creation or support escalation flow is treated as valid."}
        if _RE_CONTACTS.search(transcript):
            return {"auto_ok": True, "auto_ok_type": "contacts", "auto_ok_reason": "Contact-request flow is treated as valid."}
        return {"auto_ok": False, "auto_ok_type": "", "auto_ok_reason": ""}

    def _mvp_events(self, transcript: str) -> dict[str, str | bool]:
        ticket_created = bool(_RE_TICKET_CREATED.search(transcript))
        feedback_positive = bool(_RE_FEEDBACK_POS.search(transcript))
        feedback_negative = bool(_RE_FEEDBACK_NEG.search(transcript))
        flags: list[str] = []
        if ticket_created:
            flags.append("ticket_created")
        if feedback_positive:
            flags.append("feedback_positive")
        if feedback_negative:
            flags.append("feedback_negative")
        return {
            "ticket_created": ticket_created,
            "feedback_positive": feedback_positive,
            "feedback_negative": feedback_negative,
            "event": ",".join(flags),
        }

    def _build_requests_table(self, df: pd.DataFrame) -> pd.DataFrame:
        rows: list[dict[str, object]] = []
        checker_cache: dict[str, tuple[str, str, str | None]] = {}
        judge_cache: dict[str, tuple[float, str]] = {}

        for thread_id, group in df.groupby("thread_id", sort=False):
            group = group.sort_values("ts", kind="mergesort")
            user_messages = group[(group["speaker"] == "USER") & (group["text"].astype(str).str.strip() != "")]
            if user_messages.empty:
                continue

            first_user = user_messages.iloc[0]
            assistant_messages = group[(group["speaker"] == "ASSISTANT") & (group["ts"] >= first_user["ts"])]
            first_assistant_text = assistant_messages.iloc[0]["text"] if not assistant_messages.empty else ""

            transcript = self._format_transcript(group)
            auto_flags = self._auto_ok_flags(transcript)
            events = self._mvp_events(transcript)
            turns = self._build_turns_from_thread(group)
            dialog_turns = self._format_turns_for_judge(turns)

            user_only = "\n".join(f"USER: {turn.user_text}" for turn in turns if turn.user_text).strip()
            topic = self._quality_service.classify_topic(user_only or transcript, TOPICS)
            if topic.topic not in TOPICS:
                topic.topic = "UNSURE"
                topic.confidence = 0.0
                topic.reason = "out_of_list"

            cache_key = hashlib.md5(transcript.encode("utf-8", errors="ignore")).hexdigest()
            if cache_key in checker_cache:
                verdict, method, debug = checker_cache[cache_key]
            else:
                result = self._quality_service.check_answered(transcript)
                verdict, method, debug = result.verdict, result.method, result.raw
                checker_cache[cache_key] = (verdict, method, debug)

            if auto_flags["auto_ok"]:
                verdict, method, debug = "answered", "rule", str(auto_flags["auto_ok_type"])

            response_time_s = None
            if not assistant_messages.empty and pd.notna(first_user["ts"]):
                response_time_s = (assistant_messages.iloc[0]["ts"] - first_user["ts"]).total_seconds()

            valid_ts = group["ts"].dropna()
            dialog_duration_s = (valid_ts.max() - valid_ts.min()).total_seconds() if len(valid_ts) >= 2 else None

            score_1_5 = None
            score_reason = ""
            rag_topk_ids = ""
            rag_topk_compact = ""
            top1_sim = None
            top1_answer_id = None

            if self._settings.enable_correctness_check and self._retrieval_service is not None:
                retrieved: list = []
                for turn in turns:
                    if turn.user_text:
                        retrieved.extend(self._retrieval_service.retrieve(turn.user_text, top_k=self._settings.rag_top_k))
                merged = self._retrieval_service.dedup_and_rank(retrieved, limit=self._settings.rag_limit)
                rag_topk_ids = ",".join(chunk.answer_id for chunk in merged)
                rag_topk_compact = self._retrieval_service.format_compact(merged)
                if merged:
                    top1_sim = merged[0].score
                    top1_answer_id = merged[0].answer_id
                references = self._retrieval_service.format_references(merged)
                judge_key = hashlib.md5((dialog_turns + "\n\n" + references).encode("utf-8", errors="ignore")).hexdigest()
                if judge_key in judge_cache:
                    score_1_5, score_reason = judge_cache[judge_key]
                else:
                    judge_result = self._quality_service.judge_correctness(dialog_turns, references)
                    score_1_5, score_reason = float(judge_result.score), judge_result.reason
                    judge_cache[judge_key] = (score_1_5, score_reason)
                if verdict == "not_answered" and score_1_5 is not None:
                    score_1_5 = min(score_1_5, 2.0)

            rows.append(
                {
                    "thread_id": thread_id,
                    "user_id": first_user["user_id"],
                    "request_ts": first_user["ts"],
                    "request_text": first_user["text"],
                    "assistant_first_reply_ts": assistant_messages.iloc[0]["ts"] if not assistant_messages.empty else pd.NaT,
                    "assistant_first_reply_text": first_assistant_text,
                    "transcript": transcript,
                    "verdict": verdict,
                    "method": method,
                    "debug": debug,
                    "auto_ok": bool(auto_flags["auto_ok"]),
                    "auto_ok_type": auto_flags["auto_ok_type"],
                    "auto_ok_reason": auto_flags["auto_ok_reason"],
                    "response_time_s": response_time_s,
                    "dialog_duration_s": dialog_duration_s,
                    "messages_in_thread": len(group),
                    "turns_count": len(turns),
                    "score_1_5": score_1_5,
                    "score_reason": score_reason,
                    "rag_topk_ids": rag_topk_ids,
                    "rag_topk_compact": rag_topk_compact,
                    "top1_sim": top1_sim,
                    "top1_answer_id": top1_answer_id,
                    "topic": topic.topic,
                    "topic_confidence": topic.confidence,
                    "topic_reason": topic.reason,
                    "event": events["event"],
                    "ticket_created": events["ticket_created"],
                    "feedback_positive": events["feedback_positive"],
                    "feedback_negative": events["feedback_negative"],
                }
            )
        return pd.DataFrame(rows)

    def _build_summary(self, df: pd.DataFrame) -> pd.DataFrame:
        total = len(df)
        answered = int((df["verdict"] == "answered").sum()) if total else 0
        answer_rate = float(answered / total) if total else 0.0
        avg_score = None
        median_score = None
        if total and "score_1_5" in df.columns:
            score_series = pd.to_numeric(df["score_1_5"], errors="coerce").dropna()
            if len(score_series):
                avg_score = float(score_series.mean())
                median_score = float(score_series.median())

        median_rt = None
        if total and "response_time_s" in df.columns:
            rt_series = pd.to_numeric(df["response_time_s"], errors="coerce").dropna()
            if len(rt_series):
                median_rt = float(rt_series.median())

        return pd.DataFrame(
            [
                {
                    "dialogs_total": total,
                    "dialogs_answered": answered,
                    "answer_rate": answer_rate,
                    "avg_score_1_5": avg_score,
                    "median_score_1_5": median_score,
                    "median_first_response_time_s": median_rt,
                    "tickets_created": int((df["ticket_created"] == True).sum()) if total and "ticket_created" in df.columns else 0,
                    "feedback_positive": int((df["feedback_positive"] == True).sum()) if total and "feedback_positive" in df.columns else 0,
                    "feedback_negative": int((df["feedback_negative"] == True).sum()) if total and "feedback_negative" in df.columns else 0,
                }
            ]
        )
