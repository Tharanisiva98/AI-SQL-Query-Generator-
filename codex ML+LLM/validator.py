"""SQL validation utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Set

import sqlparse
from sqlfluff.core import Linter


SchemaDict = Dict[str, List[str]]


@dataclass
class ValidationResult:
    is_valid: bool
    message: str
    normalized_sql: str = ""
    warnings: list[str] = field(default_factory=list)


class SQLValidator:
    """Validate generated SQL for syntax and safety."""

    DANGEROUS_KEYWORDS = {"DROP", "DELETE", "TRUNCATE", "ALTER", "INSERT", "UPDATE"}
    RESERVED_WORDS = {
        "SELECT",
        "FROM",
        "WHERE",
        "JOIN",
        "INNER",
        "LEFT",
        "RIGHT",
        "FULL",
        "OUTER",
        "ON",
        "GROUP",
        "BY",
        "ORDER",
        "HAVING",
        "LIMIT",
        "AS",
        "AND",
        "OR",
        "NOT",
        "DISTINCT",
        "DESC",
        "ASC",
        "CASE",
        "WHEN",
        "THEN",
        "ELSE",
        "END",
        "IN",
        "IS",
        "NULL",
        "LIKE",
        "BETWEEN",
    }

    def __init__(self, schema: SchemaDict, dialect: str = "sqlite") -> None:
        self.schema = schema
        self.dialect = dialect
        self._all_columns = {col for cols in schema.values() for col in cols}

    def validate(self, sql: str) -> ValidationResult:
        normalized = sql.strip().rstrip(";")
        if not normalized:
            return ValidationResult(False, "Generated SQL is empty.")

        if self._contains_dangerous_keywords(normalized):
            return ValidationResult(False, "Only read-only SELECT queries are allowed.")

        parsed = sqlparse.parse(normalized)
        if not parsed:
            return ValidationResult(False, "Failed to parse SQL statement.")
        if len(parsed) > 1:
            return ValidationResult(False, "Only one SQL statement is allowed.")

        statement = parsed[0]
        if statement.get_type() != "SELECT":
            return ValidationResult(False, "Only SELECT queries are allowed.")

        syntax_ok, syntax_message = self._validate_with_sqlfluff(normalized)
        if not syntax_ok:
            return ValidationResult(False, syntax_message)

        names_ok, names_message = self._validate_schema_names(normalized)
        if not names_ok:
            return ValidationResult(False, names_message)

        return ValidationResult(True, "SQL validation passed.", normalized_sql=normalized + ";")

    def _contains_dangerous_keywords(self, sql: str) -> bool:
        upper_sql = sql.upper()
        return any(re.search(rf"\b{kw}\b", upper_sql) for kw in self.DANGEROUS_KEYWORDS)

    def _validate_with_sqlfluff(self, sql: str) -> tuple[bool, str]:
        try:
            linter = Linter(dialect=self.dialect if self.dialect in {"sqlite", "postgres"} else "ansi")
            parsed = linter.parse_string(sql)
            violations = getattr(parsed, "violations", []) or []
            parse_issues = [v for v in violations if "parse" in str(v).lower()]
            if parse_issues:
                return False, f"SQL syntax error: {parse_issues[0]}"
            return True, "Syntax check passed."
        except Exception as exc:
            return False, f"SQL syntax validation failed: {exc}"

    def _validate_schema_names(self, sql: str) -> tuple[bool, str]:
        table_aliases = self._extract_table_aliases(sql)
        tables = set(table_aliases.values())
        if not tables:
            return False, "No valid table reference found in query."

        unknown_tables = [t for t in tables if t not in self.schema]
        if unknown_tables:
            return False, f"Unknown table(s): {', '.join(sorted(unknown_tables))}"

        for ref_table, ref_col in self._extract_qualified_columns(sql):
            table_name = table_aliases.get(ref_table, ref_table)
            if table_name not in self.schema:
                return False, f"Unknown table/alias in column reference: {ref_table}.{ref_col}"
            if ref_col not in self.schema[table_name]:
                return False, f"Unknown column: {table_name}.{ref_col}"

        unqualified_cols = self._extract_unqualified_columns(sql, table_aliases)
        allowed_cols = {col for table in tables for col in self.schema.get(table, [])}
        for col in unqualified_cols:
            if col not in allowed_cols and col not in self._all_columns:
                return False, f"Unknown column: {col}"
        return True, "Schema references are valid."

    @staticmethod
    def _extract_table_aliases(sql: str) -> Dict[str, str]:
        aliases: Dict[str, str] = {}
        pattern = re.compile(
            r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*)?",
            re.IGNORECASE,
        )
        for match in pattern.finditer(sql):
            table = match.group(1)
            alias = match.group(2)
            aliases[table] = table
            if alias and alias.upper() not in SQLValidator.RESERVED_WORDS:
                aliases[alias] = table
        return aliases

    @staticmethod
    def _extract_qualified_columns(sql: str) -> Set[tuple[str, str]]:
        refs: Set[tuple[str, str]] = set()
        for table, col in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b", sql):
            refs.add((table, col))
        return refs

    def _extract_unqualified_columns(self, sql: str, table_aliases: Dict[str, str]) -> Set[str]:
        scrubbed = re.sub(r"'[^']*'", " ", sql)
        scrubbed = re.sub(r'"[^"]*"', " ", scrubbed)
        scrubbed = re.sub(r"\b\d+(\.\d+)?\b", " ", scrubbed)

        words = re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", scrubbed)
        tables_and_aliases = set(table_aliases.keys()) | set(table_aliases.values())
        possible_funcs = {m.group(1).upper() for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", scrubbed)}
        select_aliases = {
            m.group(1) for m in re.finditer(r"\bAS\s+([A-Za-z_][A-Za-z0-9_]*)\b", scrubbed, flags=re.IGNORECASE)
        }

        candidates: Set[str] = set()
        for word in words:
            upper = word.upper()
            if upper in self.RESERVED_WORDS:
                continue
            if upper in possible_funcs:
                continue
            if word in select_aliases:
                continue
            if word in tables_and_aliases:
                continue
            if re.search(rf"\b{word}\s*\.", scrubbed):
                continue
            candidates.add(word)
        return candidates
