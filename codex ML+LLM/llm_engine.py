"""LLM interactions for SQL generation and explanation."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Optional

from google import genai
from google.genai import types
from dotenv import load_dotenv


SQL_PROMPT_TEMPLATE = """You are a SQL expert. Given this database schema:
{schema}

Convert this natural language question into SQL:
{question}

Rules:
- Return ONLY SQL query
- Use correct table and column names
- Use JOINs where necessary
- Add LIMIT 1000 if not specified"""


class LLMEngine:
    """Wrapper around Gemini for SQL generation and explanation tasks."""

    def __init__(self, model: str = "gemini-2.0-flash") -> None:
        project_env = Path(__file__).resolve().parent / ".env"
        load_dotenv(dotenv_path=project_env, override=False)
        api_key = (
            os.getenv("GEMINI_API_KEY")
            or os.getenv("\ufeffGEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
        )
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY is not set. Please configure it in your environment."
            )
        self.model = model
        self.client = genai.Client(api_key=api_key)
        self.fallback_models = ("gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-2.5-flash")

    def generate_sql(self, schema_text: str, question: str, context: Optional[str] = None) -> str:
        """Generate SQL from natural language using schema-aware prompting."""
        prompt = SQL_PROMPT_TEMPLATE.format(schema=schema_text, question=question)
        if context:
            prompt = f"Conversation context:\n{context}\n\n{prompt}"

        full_prompt = (
            "System instruction: You generate SQL only. "
            "Return exactly one SQL SELECT statement and nothing else.\n\n"
            f"{prompt}"
        )
        response = self._generate_with_fallback(
            contents=full_prompt,
            config=types.GenerateContentConfig(temperature=0),
        )
        sql = self._extract_text(response)
        return self._clean_sql(sql)

    def explain_sql(self, schema_text: str, sql_query: str) -> str:
        """Explain SQL query in plain English."""
        explanation_prompt = (
            "Explain this SQL query in simple English step by step. "
            "Call out joins, filters, and aggregations.\n\n"
            f"Schema:\n{schema_text}\n\nSQL:\n{sql_query}"
        )
        full_prompt = (
            "System instruction: You are a helpful SQL teacher. Be concise and clear.\n\n"
            f"{explanation_prompt}"
        )
        response = self._generate_with_fallback(
            contents=full_prompt,
            config=types.GenerateContentConfig(temperature=0.2),
        )
        return self._extract_text(response).strip()

    def _generate_with_fallback(
        self, *, contents: str, config: types.GenerateContentConfig
    ) -> object:
        """Call Gemini with requested model, then known fallbacks when model is unavailable."""
        model_order = [self.model] + [m for m in self.fallback_models if m != self.model]
        last_error: Exception | None = None

        for model_name in model_order:
            try:
                return self._generate_once(model_name=model_name, contents=contents, config=config)
            except Exception as exc:
                last_error = exc
                error_text = str(exc).lower()
                if "not_found" not in error_text and "not found" not in error_text:
                    raise

        available_models: list[str] = []
        try:
            for model in self.client.models.list():
                name = getattr(model, "name", "")
                if name:
                    available_models.append(name.replace("models/", ""))
        except Exception:
            pass

        hint = ""
        if available_models:
            preview = ", ".join(available_models[:10])
            hint = f" Available models include: {preview}"
        raise ValueError(
            "No supported Gemini model was found for this API key."
            " Set GEMINI_MODEL to a valid model for your account." + hint
        ) from last_error

    def _generate_once(
        self, *, model_name: str, contents: str, config: types.GenerateContentConfig
    ) -> object:
        """Generate content with quota-aware retry/error messaging."""
        try:
            return self.client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            error_text = str(exc)
            lowered = error_text.lower()
            if "resource_exhausted" not in lowered and "quota exceeded" not in lowered:
                raise

            retry_seconds = self._extract_retry_seconds(error_text)
            has_zero_limit = "limit: 0" in lowered

            # Retry only when Google provides a short retry window and quota is not hard-zero.
            if retry_seconds and retry_seconds <= 60 and not has_zero_limit:
                time.sleep(retry_seconds + 1)
                return self.client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )

            retry_hint = (
                f" Retry after ~{retry_seconds} seconds."
                if retry_seconds
                else " Retry after a short wait."
            )
            plan_hint = (
                " Your current project reports free-tier limit 0 for this model."
                " Enable Gemini API billing/quota in Google AI Studio/Google Cloud,"
                " or use a different API key/project with available quota."
                if has_zero_limit
                else " Check Gemini API quota and billing for this project."
            )
            raise RuntimeError("Gemini quota exceeded." + retry_hint + plan_hint) from exc

    @staticmethod
    def _clean_sql(raw_sql: str) -> str:
        """Strip markdown wrappers and return plain SQL."""
        cleaned = raw_sql.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.replace("sql\n", "", 1).replace("SQL\n", "", 1)
        return cleaned.strip().rstrip(";") + ";"

    @staticmethod
    def _extract_text(response: object) -> str:
        """Safely extract text from Gemini response objects."""
        text = getattr(response, "text", None)
        if text:
            return text

        candidates = getattr(response, "candidates", None) or []
        if candidates:
            content = getattr(candidates[0], "content", None)
            parts = getattr(content, "parts", None) or []
            chunks = []
            for part in parts:
                chunk = getattr(part, "text", None)
                if chunk:
                    chunks.append(chunk)
            if chunks:
                return "\n".join(chunks)
        return ""

    @staticmethod
    def _extract_retry_seconds(error_text: str) -> Optional[int]:
        """Extract retry delay in seconds from Gemini error payload/text."""
        match = re.search(r"retry in\s+([0-9]+(?:\.[0-9]+)?)s", error_text, flags=re.IGNORECASE)
        if match:
            return int(float(match.group(1)))
        match = re.search(r"retryDelay['\"]?\s*:\s*['\"]?([0-9]+)s", error_text, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
        return None
