"""Database schema extraction and prompt formatting."""

from __future__ import annotations

import sqlite3
from typing import Dict, List

from sqlalchemy import create_engine, inspect


SchemaDict = Dict[str, List[str]]


def load_schema(db_type: str, sqlite_path: str | None = None, postgres_url: str | None = None) -> SchemaDict:
    """Load schema for SQLite or PostgreSQL."""
    if db_type == "sqlite":
        if not sqlite_path:
            raise ValueError("SQLite path is required.")
        return load_sqlite_schema(sqlite_path)
    if db_type == "postgres":
        if not postgres_url:
            raise ValueError("PostgreSQL URL is required.")
        return load_postgres_schema(postgres_url)
    raise ValueError(f"Unsupported db_type: {db_type}")


def load_sqlite_schema(db_path: str) -> SchemaDict:
    """Extract table/column schema from SQLite."""
    schema: SchemaDict = {}
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name;
            """
        )
        tables = [row[0] for row in cursor.fetchall()]

        for table in tables:
            cursor.execute(f"PRAGMA table_info('{table}')")
            cols = [row[1] for row in cursor.fetchall()]
            schema[table] = cols
    finally:
        conn.close()
    return schema


def load_postgres_schema(postgres_url: str) -> SchemaDict:
    """Extract table/column schema from PostgreSQL public schema."""
    schema: SchemaDict = {}
    engine = create_engine(postgres_url)
    inspector = inspect(engine)
    for table in sorted(inspector.get_table_names(schema="public")):
        cols = [col["name"] for col in inspector.get_columns(table, schema="public")]
        schema[table] = cols
    return schema


def format_schema_for_prompt(schema: SchemaDict) -> str:
    """Format schema text for LLM prompt injection."""
    if not schema:
        return "No tables found."
    lines: list[str] = []
    for table, cols in schema.items():
        lines.append(f"Table: {table}")
        lines.append(f"Columns: {', '.join(cols)}")
        lines.append("")
    return "\n".join(lines).strip()

