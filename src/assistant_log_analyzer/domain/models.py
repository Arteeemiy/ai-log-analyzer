from dataclasses import dataclass


@dataclass
class DialogTurn:
    turn_idx: int
    user_text: str
    assistant_text: str


@dataclass
class RetrievedChunk:
    answer_id: str
    category: str
    answer: str
    score: float
    queries: str | None = None
