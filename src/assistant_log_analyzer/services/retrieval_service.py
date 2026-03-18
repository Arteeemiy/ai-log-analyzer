from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ..clients.vector_store_client import VectorStoreClient
from ..domain.models import RetrievedChunk


class RetrievalService:
    def __init__(self, vector_store_client: VectorStoreClient):
        self._vector_store_client = vector_store_client

    def retrieve(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        result = self._vector_store_client.collection.query(
            query_texts=[query],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
        output: list[RetrievedChunk] = []
        for answer_id, document, metadata, distance in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        ):
            output.append(
                RetrievedChunk(
                    answer_id=str(answer_id),
                    category=str((metadata or {}).get("category", "UNSPECIFIED")),
                    answer=str(document),
                    score=1.0 - float(distance),
                    queries=str((metadata or {}).get("queries", "")) or None,
                )
            )
        return output

    @staticmethod
    def format_references(chunks: list[RetrievedChunk], max_chars_per_chunk: int = 420) -> str:
        parts: list[str] = []
        for index, chunk in enumerate(chunks, 1):
            answer = chunk.answer.strip()
            if len(answer) > max_chars_per_chunk:
                answer = answer[:max_chars_per_chunk].rstrip() + "…"
            parts.append(
                f"[REF {index}] answer_id={chunk.answer_id} category={chunk.category}\n{answer}\n"
            )
        return "\n".join(parts).strip()

    @staticmethod
    def format_compact(chunks: list[RetrievedChunk], max_chars_each: int = 180) -> str:
        lines: list[str] = []
        for chunk in chunks:
            answer = chunk.answer.replace("\n", " ").strip()
            if len(answer) > max_chars_each:
                answer = answer[:max_chars_each] + "…"
            lines.append(f"[{chunk.answer_id} | {chunk.category} | {chunk.score:.3f}] {answer}")
        return "\n".join(lines)

    @staticmethod
    def dedup_and_rank(chunks: list[RetrievedChunk], limit: int = 25) -> list[RetrievedChunk]:
        best_by_id: dict[str, RetrievedChunk] = {}
        for chunk in chunks:
            if chunk.answer_id not in best_by_id or chunk.score > best_by_id[chunk.answer_id].score:
                best_by_id[chunk.answer_id] = chunk
        return sorted(best_by_id.values(), key=lambda item: item.score, reverse=True)[:limit]


def build_index_from_jsonl(jsonl_path: str, vector_store_client: VectorStoreClient) -> int:
    groups: dict[str, dict[str, object]] = defaultdict(lambda: {"category": "UNSPECIFIED", "answer": "", "queries": []})
    with Path(jsonl_path).open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            obj = json.loads(line)
            answer_id = str(obj["answer_id"])
            groups[answer_id]["category"] = str(obj.get("category", "UNSPECIFIED"))
            groups[answer_id]["answer"] = str(obj["answer"])
            query = str(obj.get("query", "")).strip()
            if query:
                groups[answer_id]["queries"].append(query)

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, str]] = []
    for answer_id, data in groups.items():
        queries = list(dict.fromkeys(data["queries"]))
        ids.append(answer_id)
        documents.append(str(data["answer"]))
        metadatas.append({"category": str(data["category"]), "queries": "\n".join(queries)})

    collection = vector_store_client.collection
    existing = collection.get()
    if existing.get("ids"):
        collection.delete(ids=existing["ids"])
    if ids:
        collection.add(ids=ids, documents=documents, metadatas=metadatas)
    return len(ids)
