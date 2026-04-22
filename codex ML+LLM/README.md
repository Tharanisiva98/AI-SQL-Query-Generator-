# AI SQL Query Generator - Convert Natural Language to SQL

Production-ready Streamlit application that converts plain-English questions into safe, validated SQL using Google Gemini, executes against SQLite/PostgreSQL, and explains the query in simple English.

## Features
- Natural language to SQL generation with schema-aware prompting.
- Dynamic schema loading from SQLite and PostgreSQL.
- Dataset upload from the Streamlit sidebar for SQLite and CSV files.
- SQL safety and syntax validation using `sqlparse` + `sqlfluff`.
- Strict read-only policy: only `SELECT` allowed.
- Dangerous query blocking: `DROP`, `DELETE`, `TRUNCATE`, `ALTER`, `INSERT`, `UPDATE`.
- Table/column reference checks against loaded schema.
- Safe execution engine with automatic `LIMIT 1000` if missing.
- Results rendered as Pandas dataframe.
- Query explanation (joins, filters, aggregation) using LLM.
- Query refinement with feedback/context.
- Sidebar schema browser and query history.
- CSV download for current results and full history.
- Optional chart visualization and dark mode.

## Project Structure
```text
.
|- app.py
|- llm_engine.py
|- db_utils.py
|- validator.py
|- schema_loader.py
|- utils.py
|- requirements.txt
|- sample_data/
   |- create_sample_db.sql
   |- create_sample_db.py
   |- company.db  (created by script)
```

## Setup Instructions
1. Create and activate a virtual environment (Python 3.10+):
```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

If you installed earlier dependencies before this SDK update, run:
```bash
pip uninstall -y google-generativeai
pip install -r requirements.txt
```

3. Set your Gemini API key (recommended in `.env`):
```bash
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-2.0-flash
```

Or set environment variables directly:
```bash
# Windows PowerShell
$env:GEMINI_API_KEY="your_api_key_here"

# macOS/Linux
export GEMINI_API_KEY="your_api_key_here"

# Optional: set model name
# Windows PowerShell
$env:GEMINI_MODEL="gemini-2.0-flash"

# macOS/Linux
export GEMINI_MODEL="gemini-2.0-flash"
```

4. Create sample SQLite DB:
```bash
python sample_data/create_sample_db.py
```

5. Start app:
```bash
streamlit run app.py
```

## Upload Your Own Dataset
- In the sidebar, keep `Database` set to `SQLite`.
- Use `Dataset Upload` to upload one of:
  - `.db`, `.sqlite`, `.sqlite3`
  - `.csv`
- SQLite files are used directly.
- CSV files are converted into a local SQLite database inside `uploaded_data/`, with the table name derived from the file name.
- After upload, the `SQLite file path` field is auto-filled and the schema browser updates automatically.

## PostgreSQL Support
In sidebar:
- Select `PostgreSQL`.
- Provide URL like:
`postgresql+psycopg2://user:password@host:5432/dbname`

## Example Queries for Testing
- `Show all customers from New York.`
- `List top 5 customers by total order value.`
- `Show monthly sales totals for 2025.`
- `Find products never ordered.`
- `Show total sales handled by each employee.`

## Notes
- The SQL generation prompt template in `llm_engine.py` follows the exact required format.
- Only a single `SELECT` statement is accepted.
- Invalid SQL and empty result cases are handled with user-friendly messaging.

## Troubleshooting
- `429 RESOURCE_EXHAUSTED` with `limit: 0` means your Gemini project/key currently has no usable quota for that model.
- Fix:
  1. Enable Gemini API billing/quota in Google AI Studio / Google Cloud for the same project.
  2. Or use another API key/project with active quota.
  3. Optionally switch `GEMINI_MODEL` to a model available for your key.

