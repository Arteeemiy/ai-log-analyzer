import pandas as pd

from assistant_log_analyzer.services.session_service import SessionService


def test_add_thread_ids_splits_long_gap() -> None:
    df = pd.DataFrame(
        {
            "user_id": ["u1", "u1"],
            "ts": pd.to_datetime(["2025-01-01T10:00:00", "2025-01-01T10:20:00"]),
            "speaker": ["USER", "ASSISTANT"],
            "text": ["hello", "hi"],
        }
    )
    result = SessionService().add_thread_ids(df, gap_minutes=10)
    assert result["thread_id"].tolist() == ["u1__s001", "u1__s002"]
