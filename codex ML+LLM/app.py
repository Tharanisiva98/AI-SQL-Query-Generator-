"""Streamlit app: AI SQL Query Generator."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from db_utils import execute_query
from llm_engine import LLMEngine
from schema_loader import format_schema_for_prompt, load_schema
from utils import dataframe_to_csv_bytes, get_dark_mode_css, history_to_dataframe, now_ts
from validator import SQLValidator


st.set_page_config(page_title="AI SQL Query Generator", page_icon=":bar_chart:", layout="wide")
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env", override=False)

UPLOAD_DIR = Path(__file__).resolve().parent / "uploaded_data"


def init_state() -> None:
    defaults = {
        "history": [],
        "chat_context": [],
        "last_result_df": pd.DataFrame(),
        "last_sql": "",
        "last_validation_message": "",
        "last_explanation": "",
        "uploaded_sqlite_path": "",
        "uploaded_dataset_name": "",
        "last_uploaded_token": "",
        "sqlite_path_input": "sample_data/company.db",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def sanitize_identifier(raw_name: str) -> str:
    """Convert file names into SQLite-safe table/file identifiers."""
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw_name.strip())
    cleaned = cleaned.strip("_").lower()
    if not cleaned:
        return "uploaded_dataset"
    if cleaned[0].isdigit():
        cleaned = f"dataset_{cleaned}"
    return cleaned


def save_uploaded_sqlite(uploaded_file: Any) -> str:
    """Persist an uploaded SQLite database to the project upload directory."""
    UPLOAD_DIR.mkdir(exist_ok=True)
    suffix = Path(uploaded_file.name).suffix.lower() or ".db"
    target_name = f"{sanitize_identifier(Path(uploaded_file.name).stem)}{suffix}"
    target_path = UPLOAD_DIR / target_name
    target_path.write_bytes(uploaded_file.getbuffer())
    return str(target_path)


def csv_to_sqlite(uploaded_file: Any) -> tuple[str, str, int]:
    """Load an uploaded CSV into a local SQLite database and return db path, table, row count."""
    UPLOAD_DIR.mkdir(exist_ok=True)
    table_name = sanitize_identifier(Path(uploaded_file.name).stem)
    db_path = UPLOAD_DIR / f"{table_name}.db"
    df = pd.read_csv(uploaded_file)
    if df.empty:
        raise ValueError("The uploaded CSV is empty.")

    df.columns = [sanitize_identifier(str(col)) for col in df.columns]
    with sqlite3.connect(db_path) as conn:
        df.to_sql(table_name, conn, if_exists="replace", index=False)
    return str(db_path), table_name, len(df)


def handle_sqlite_upload() -> None:
    """Render upload controls and persist uploaded SQLite/CSV datasets."""
    st.sidebar.markdown("---")
    st.sidebar.subheader("Dataset Upload")
    uploaded_file = st.sidebar.file_uploader(
        "Upload a SQLite database or CSV file",
        type=["db", "sqlite", "sqlite3", "csv"],
        help="CSV files are converted into a SQLite table automatically.",
    )

    if uploaded_file is not None:
        token = f"{uploaded_file.name}:{uploaded_file.size}"
        if token != st.session_state.last_uploaded_token:
            suffix = Path(uploaded_file.name).suffix.lower()
            try:
                if suffix in {".db", ".sqlite", ".sqlite3"}:
                    saved_path = save_uploaded_sqlite(uploaded_file)
                    st.session_state.uploaded_sqlite_path = saved_path
                    st.session_state.sqlite_path_input = saved_path
                    st.session_state.uploaded_dataset_name = uploaded_file.name
                    st.session_state.last_uploaded_token = token
                    st.sidebar.success(f"SQLite dataset ready: {uploaded_file.name}")
                elif suffix == ".csv":
                    saved_path, table_name, row_count = csv_to_sqlite(uploaded_file)
                    st.session_state.uploaded_sqlite_path = saved_path
                    st.session_state.sqlite_path_input = saved_path
                    st.session_state.uploaded_dataset_name = uploaded_file.name
                    st.session_state.last_uploaded_token = token
                    st.sidebar.success(
                        f"CSV imported into table '{table_name}' with {row_count} rows."
                    )
                else:
                    st.sidebar.error("Unsupported file type. Upload .db, .sqlite, .sqlite3, or .csv.")
            except Exception as exc:
                st.sidebar.error(f"Upload failed: {exc}")

    if st.session_state.uploaded_sqlite_path:
        st.sidebar.caption(f"Active uploaded dataset: {st.session_state.uploaded_dataset_name}")
        if st.sidebar.button("Use sample database instead"):
            st.session_state.uploaded_sqlite_path = ""
            st.session_state.uploaded_dataset_name = ""
            st.session_state.last_uploaded_token = ""
            st.session_state.sqlite_path_input = "sample_data/company.db"
            st.rerun()


def build_context(max_items: int = 5) -> str:
    """Build short context string from last interactions."""
    items = st.session_state.chat_context[-max_items:]
    lines: list[str] = []
    for item in items:
        lines.append(f"Question: {item['question']}")
        lines.append(f"SQL: {item['sql']}")
        if item.get("feedback"):
            lines.append(f"Feedback: {item['feedback']}")
        lines.append("")
    return "\n".join(lines).strip()


def run_pipeline(
    *,
    user_question: str,
    schema_text: str,
    schema_dict: Dict[str, List[str]],
    db_type: str,
    sqlite_path: Optional[str],
    postgres_url: Optional[str],
    llm_model: str,
    feedback: Optional[str] = None,
) -> None:
    """Generate -> validate -> execute -> explain and update UI state."""
    context = build_context()
    if feedback:
        context = f"{context}\nAdditional user feedback: {feedback}".strip()

    llm = LLMEngine(model=llm_model)
    generated_sql = llm.generate_sql(schema_text=schema_text, question=user_question, context=context)
    st.session_state.last_sql = generated_sql
    st.code(generated_sql, language="sql")

    validator = SQLValidator(schema=schema_dict, dialect="postgres" if db_type == "postgres" else "sqlite")
    validation = validator.validate(generated_sql)
    st.session_state.last_validation_message = validation.message

    if not validation.is_valid:
        st.error(f"Validation failed: {validation.message}")
        return

    st.success(f"Validation passed: {validation.message}")
    df, exec_error, executed_sql = execute_query(
        validation.normalized_sql,
        db_type=db_type,
        sqlite_path=sqlite_path,
        postgres_url=postgres_url,
    )

    st.caption("Executed SQL (safe):")
    st.code(executed_sql, language="sql")

    if exec_error:
        st.error(exec_error)
        return

    if df.empty:
        st.info("No data found")
    else:
        st.dataframe(df, use_container_width=True)
        st.session_state.last_result_df = df

    with st.spinner("Explaining query..."):
        explanation = llm.explain_sql(schema_text=schema_text, sql_query=executed_sql)
    st.session_state.last_explanation = explanation
    st.markdown("### Query Explanation")
    st.write(explanation)

    st.session_state.history.append(
        {
            "timestamp": now_ts(),
            "question": user_question,
            "sql": executed_sql,
            "feedback": feedback or "",
            "row_count": int(len(df)),
            "results": df.to_dict(orient="records"),
            "result_preview_csv": df.head(100).to_csv(index=False),
            "explanation": explanation,
        }
    )
    st.session_state.chat_context.append(
        {"question": user_question, "sql": executed_sql, "feedback": feedback or ""}
    )


def render_chart_section(df: pd.DataFrame) -> None:
    """Optional chart visualization for result dataframe."""
    if df.empty or len(df.columns) < 2:
        return

    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not numeric_cols:
        return

    st.markdown("### Visualization")
    x_col = st.selectbox("X-axis", options=list(df.columns), key="chart_x")
    y_col = st.selectbox("Y-axis", options=numeric_cols, key="chart_y")
    chart_type = st.radio("Chart type", options=["Bar", "Line"], horizontal=True, key="chart_type")
    chart_df = df[[x_col, y_col]].dropna().set_index(x_col)

    if chart_type == "Bar":
        st.bar_chart(chart_df)
    else:
        st.line_chart(chart_df)


def render_sidebar_controls() -> tuple[str, str, str, str, bool]:
    """Render sidebar input controls."""
    st.sidebar.header("Settings")
    dark_mode = st.sidebar.toggle("Dark mode", value=False)
    db_type_label = st.sidebar.radio("Database", options=["SQLite", "PostgreSQL"], index=0)
    db_type = "sqlite" if db_type_label == "SQLite" else "postgres"
    if db_type == "sqlite":
        handle_sqlite_upload()
    sqlite_path = st.sidebar.text_input("SQLite file path", key="sqlite_path_input")
    postgres_url = st.sidebar.text_input(
        "PostgreSQL URL",
        value=os.getenv("POSTGRES_URL", ""),
        placeholder="postgresql+psycopg2://user:pass@host:5432/dbname",
    )
    model = st.sidebar.text_input("LLM model", value=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"))
    return db_type, sqlite_path, postgres_url, model, dark_mode


def render_sidebar_data(schema: Dict[str, List[str]]) -> None:
    """Render sidebar schema and history panels."""
    st.sidebar.markdown("---")
    st.sidebar.subheader("Schema Browser")
    if not schema:
        st.sidebar.info("No schema loaded.")
    for table, columns in schema.items():
        with st.sidebar.expander(table):
            st.write(", ".join(columns))

    st.sidebar.markdown("---")
    st.sidebar.subheader("Query History")
    if not st.session_state.history:
        st.sidebar.caption("No queries yet.")
    for item in reversed(st.session_state.history[-10:]):
        with st.sidebar.expander(f"{item['timestamp']} - {item['question'][:30]}"):
            st.code(item["sql"], language="sql")
            st.caption(f"Rows: {item['row_count']}")

    history_df = history_to_dataframe(st.session_state.history)
    st.sidebar.download_button(
        "Download history (CSV)",
        data=history_df.to_csv(index=False).encode("utf-8"),
        file_name="query_history.csv",
        mime="text/csv",
    )


def main() -> None:
    init_state()
    st.title("AI SQL Query Generator")
    st.caption("Convert natural language into validated, safe SQL and run it against your database.")

    db_type, sqlite_path, postgres_url, model, dark_mode = render_sidebar_controls()
    if dark_mode:
        st.markdown(get_dark_mode_css(), unsafe_allow_html=True)

    schema: Dict[str, List[str]] = {}
    try:
        schema = load_schema(
            db_type=db_type,
            sqlite_path=sqlite_path if db_type == "sqlite" else None,
            postgres_url=postgres_url if db_type == "postgres" else None,
        )
        render_sidebar_data(schema=schema)
    except Exception as exc:
        st.error(f"Database connection/schema load issue: {exc}")
        return

    schema_text = format_schema_for_prompt(schema)

    with st.expander("Current Schema (for LLM prompt)", expanded=False):
        st.code(schema_text)

    question = st.text_area(
        "Ask a question in plain English",
        placeholder="Example: Show total sales by employee for 2025, highest first.",
        height=120,
    )

    if st.button("Generate SQL", type="primary"):
        if not question.strip():
            st.warning("Please enter a question.")
        else:
            try:
                run_pipeline(
                    user_question=question.strip(),
                    schema_text=schema_text,
                    schema_dict=schema,
                    db_type=db_type,
                    sqlite_path=sqlite_path,
                    postgres_url=postgres_url,
                    llm_model=model,
                )
            except Exception as exc:
                st.error(f"Generation failed: {exc}")

    st.markdown("### Query Refinement")
    feedback = st.text_input("Feedback", placeholder="This is wrong, I wanted totals grouped by month.")
    if st.button("Refine Query"):
        if not st.session_state.last_sql:
            st.warning("Generate an initial query first.")
        elif not question.strip():
            st.warning("Please keep or re-enter your original question.")
        elif not feedback.strip():
            st.warning("Please provide refinement feedback.")
        else:
            try:
                run_pipeline(
                    user_question=question.strip(),
                    schema_text=schema_text,
                    schema_dict=schema,
                    db_type=db_type,
                    sqlite_path=sqlite_path,
                    postgres_url=postgres_url,
                    llm_model=model,
                    feedback=feedback.strip(),
                )
            except Exception as exc:
                st.error(f"Refinement failed: {exc}")

    if not st.session_state.last_result_df.empty:
        st.markdown("### Latest Results Export")
        st.download_button(
            "Download latest results (CSV)",
            data=dataframe_to_csv_bytes(st.session_state.last_result_df),
            file_name="query_results.csv",
            mime="text/csv",
        )
        render_chart_section(st.session_state.last_result_df)


if __name__ == "__main__":
    main()

