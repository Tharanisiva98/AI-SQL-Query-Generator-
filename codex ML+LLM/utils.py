"""Shared helper utilities for app state and exports."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List

import pandas as pd


def now_ts() -> str:
    """Formatted local timestamp."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Convert dataframe to downloadable CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def history_to_dataframe(history: List[Dict]) -> pd.DataFrame:
    """Convert query history list to flat dataframe."""
    if not history:
        return pd.DataFrame(columns=["timestamp", "question", "sql", "row_count"])
    rows = [
        {
            "timestamp": item.get("timestamp", ""),
            "question": item.get("question", ""),
            "sql": item.get("sql", ""),
            "row_count": item.get("row_count", 0),
        }
        for item in history
    ]
    return pd.DataFrame(rows)


def get_dark_mode_css() -> str:
    """Simple dark-mode theme override."""
    return """
    <style>
    .stApp {
        background: #0f1117;
        color: #e6edf3;
    }
    [data-testid="stSidebar"] {
        background: #161b22;
    }
    .stTextInput input, .stTextArea textarea {
        background: #0d1117 !important;
        color: #e6edf3 !important;
    }
    </style>
    """

