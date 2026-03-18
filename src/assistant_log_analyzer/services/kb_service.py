from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd


def split_variants(text: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"\r?\n+", str(text)) if str(part).strip()]
    output: list[str] = []
    seen: set[str] = set()
    for part in parts:
        key = part.lower()
        if key not in seen:
            seen.add(key)
            output.append(part)
    return output


def convert_kb_xlsx_to_jsonl(xlsx_path: str, output_jsonl_path: str) -> int:
    df = pd.read_excel(xlsx_path, sheet_name=0)
    if not {"Запрос", "Ответ"}.issubset(df.columns):
        raise ValueError("Knowledge base workbook must contain columns 'Запрос' and 'Ответ'")

    category = "UNSPECIFIED"
    rows: list[dict[str, str]] = []
    for index, row in df.iterrows():
        query_value = row.get("Запрос")
        answer_value = row.get("Ответ")
        query_text = "" if pd.isna(query_value) else str(query_value).strip()
        answer_text = "" if pd.isna(answer_value) else str(answer_value).strip()

        if not query_text and not answer_text:
            continue
        if query_text and not answer_text:
            category = query_text
            continue
        if query_text and answer_text:
            answer_id = f"row_{index + 2}"
            for variant in split_variants(query_text):
                rows.append(
                    {
                        "answer_id": answer_id,
                        "category": category,
                        "query": variant,
                        "answer": answer_text,
                    }
                )

    output_path = Path(output_jsonl_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)
