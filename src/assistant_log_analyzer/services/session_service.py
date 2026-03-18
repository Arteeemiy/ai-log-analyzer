from __future__ import annotations

import pandas as pd


class SessionService:
    def add_thread_ids(self, df: pd.DataFrame, gap_minutes: int = 10) -> pd.DataFrame:
        if "user_id" not in df.columns or "ts" not in df.columns:
            raise ValueError("Dataframe must contain user_id and ts columns")

        out = df.copy()
        gap = pd.Timedelta(minutes=gap_minutes)
        thread_ids = pd.Series(index=out.index, dtype="object")

        for user_id, group in out.groupby("user_id", sort=False):
            sorted_group = group.sort_values("ts", kind="mergesort")
            session_idx = 1
            prev_valid_ts = pd.NaT

            for idx, row in sorted_group.iterrows():
                current_ts = row["ts"]
                if pd.notna(prev_valid_ts) and pd.notna(current_ts) and (current_ts - prev_valid_ts) > gap:
                    session_idx += 1
                thread_ids.loc[idx] = f"{str(user_id).strip()}__s{session_idx:03d}"
                if pd.notna(current_ts):
                    prev_valid_ts = current_ts

        out["thread_id"] = thread_ids
        return out
