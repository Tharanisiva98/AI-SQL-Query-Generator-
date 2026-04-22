"""Database connection and safe query execution helpers."""

from __future__ import annotations

import re
import sqlite3
from typing import Optional, Tuple

import pandas as pd
from sqlalchemy import create_engine


def append_limit_if_missing(sql: str, default_limit: int = 1000) -> str:
    """Append LIMIT if absent."""
    normalized = sql.strip().rstrip(";")
    if re.search(r"\bLIMIT\s+\d+\b", normalized, flags=re.IGNORECASE):
        return normalized + ";"
    return f"{normalized} LIMIT {default_limit};"


def execute_query(
    sql: str,
    db_type: str,
    sqlite_path: Optional[str] = None,
    postgres_url: Optional[str] = None,
) -> Tuple[pd.DataFrame, Optional[str], str]:
    """
    Execute SQL and return dataframe, error, executed_sql.
    SQL is assumed validated before calling this function.
    """
    safe_sql = append_limit_if_missing(sql)
    try:
        if db_type == "sqlite":
            if not sqlite_path:
                return pd.DataFrame(), "SQLite path is required.", safe_sql
            conn = sqlite3.connect(sqlite_path)
            try:
                df = pd.read_sql_query(safe_sql, conn)
            finally:
                conn.close()
            return df, None, safe_sql

        if db_type == "postgres":
            if not postgres_url:
                return pd.DataFrame(), "PostgreSQL URL is required.", safe_sql
            engine = create_engine(postgres_url)
            with engine.connect() as conn:
                df = pd.read_sql_query(safe_sql, conn)
            return df, None, safe_sql

        return pd.DataFrame(), f"Unsupported db_type: {db_type}", safe_sql
    except Exception as exc:
        return pd.DataFrame(), f"Query execution failed: {exc}", safe_sql

