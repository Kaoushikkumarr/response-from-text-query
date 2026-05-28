"""
text_to_query.py
----------------
FastAPI application exposing three query modes via Swagger UI.

Start the server:
    uv run uvicorn text_to_query.text_to_query:app --reload --port 8000

Swagger UI:  http://127.0.0.1:8000/docs
ReDoc:       http://127.0.0.1:8000/redoc
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from contextlib import asynccontextmanager
from typing import Any

import psycopg2.extras
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from db_connection import db_connection
from text_to_query.llm import generate_sql, narrate_results
from text_to_query.schemas import (
    QueryMode,
    QueryRequest,
    QueryResponse,
    QuestionRequest,
)


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Verify DB connectivity on startup."""
    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        print("[OK] Database connection verified.")
    except Exception as exc:
        print(f"[WARN] Could not connect to database on startup: {exc}")
    yield


app = FastAPI(
    title="Text-to-Query API",
    description="""
## Natural Language → SQL for PostgreSQL

This API lets you query your PostgreSQL database using plain English.
No SQL knowledge required.

### Three Modes

| Mode | What it does |
|---|---|
| **SELECT_AI** | Generates SQL and executes it — returns the result rows |
| **SHOWSQL** | Generates SQL but does **not** execute it — returns the query for inspection |
| **NARRATE** | Executes the query then returns a plain-English business summary |

### Quick Start
1. Set `LLM_API_KEY` in your `.env` file (Groq or OpenAI key)
2. Start the server: `uv run uvicorn text_to_query.text_to_query:app --reload`
3. Open **Swagger UI** at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
    """,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _execute_sql(sql: str) -> list[dict[str, Any]]:
    """Run a SELECT query and return rows as a list of dicts."""
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
            return [dict(row) for row in rows]


def _handle_query(question: str, mode: QueryMode) -> QueryResponse:
    """Core logic shared by all endpoints."""
    try:
        sql = generate_sql(question)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM error: {exc}")

    # ── SHOWSQL: return generated SQL only ──────────────────────────────────
    if mode == QueryMode.SHOWSQL:
        return QueryResponse(mode=mode, question=question, sql=sql)

    # ── Execute the SQL ──────────────────────────────────────────────────────
    try:
        results = _execute_sql(sql)
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "SQL execution failed",
                "generated_sql": sql,
                "reason": str(exc).strip(),
            },
        )

    # ── SELECT_AI: return rows ───────────────────────────────────────────────
    if mode == QueryMode.SELECT_AI:
        return QueryResponse(
            mode=mode,
            question=question,
            sql=sql,
            results=results,
            row_count=len(results),
        )

    # ── NARRATE: add plain-English summary ───────────────────────────────────
    try:
        narrative = narrate_results(question, sql, results)
    except Exception as exc:
        narrative = f"(Narration unavailable: {exc})"

    return QueryResponse(
        mode=mode,
        question=question,
        sql=sql,
        results=results,
        row_count=len(results),
        narrative=narrative,
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
def root():
    return {"message": "Text-to-Query API is running. Visit /docs for Swagger UI."}


@app.get("/health", tags=["Health"])
def health():
    """Check if the API and database are reachable."""
    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version()")
                ver = cur.fetchone()
        return {"status": "ok", "database": ver["version"]}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


# ── Unified endpoint ────────────────────────────────────────────────────────

@app.post(
    "/query",
    response_model=QueryResponse,
    tags=["Unified"],
    summary="Run a natural-language query (choose mode in body)",
)
def query(request: QueryRequest):
    """
    **Single endpoint for all three modes.**

    Pass `mode` in the request body:
    - `SELECT_AI` — execute the query, return result rows
    - `SHOWSQL`   — return the generated SQL without running it
    - `NARRATE`   — execute the query, return a plain-English business summary

    **Example body:**
    ```json
    {
      "question": "Which city has the most customers?",
      "mode": "SELECT_AI"
    }
    ```
    """
    return _handle_query(request.question, request.mode)


@app.get(
    "/query",
    response_model=QueryResponse,
    tags=["Unified"],
    summary="Run a natural-language query via URL parameters",
)
def query_via_params(
    question: str = Query(..., description="Your natural-language question"),
    mode: QueryMode = Query(QueryMode.SELECT_AI, description="SELECT_AI | SHOWSQL | NARRATE"),
):
    """
    Same as `POST /query` but uses **query parameters** — handy for quick browser testing.

    Example:
    ```
    GET /query?question=Top 5 customers by total spend&mode=SELECT_AI
    ```
    """
    return _handle_query(question, mode)


# ── Dedicated mode endpoints ─────────────────────────────────────────────────

@app.post(
    "/select-ai",
    response_model=QueryResponse,
    tags=["Mode 1 — SELECT AI"],
    summary="Execute a natural-language query and return result rows",
)
def select_ai(request: QuestionRequest):
    """
    **Mode 1 — SELECT AI**

    Ask a question in plain English. The API generates the SQL, runs it against
    your PostgreSQL database, and returns the result rows as JSON.

    **Example questions:**
    - *"How many customers are in each city?"*
    - *"What are the top 5 products by revenue?"*
    - *"Show me all cancelled orders from last month."*
    """
    return _handle_query(request.question, QueryMode.SELECT_AI)


@app.post(
    "/showsql",
    response_model=QueryResponse,
    tags=["Mode 2 — SHOWSQL"],
    summary="Show the SQL generated from a natural-language question (no execution)",
)
def showsql(request: QuestionRequest):
    """
    **Mode 2 — SHOWSQL**

    Returns the SQL that would be executed — **without** running it.
    Great for learning SQL, verifying intent before executing on large datasets,
    or debugging unexpected results.

    **Example:**
    - Question: *"Which segment generates the highest average order value?"*
    - Response: The generated SQL query string only.
    """
    return _handle_query(request.question, QueryMode.SHOWSQL)


@app.post(
    "/narrate",
    response_model=QueryResponse,
    tags=["Mode 3 — NARRATE"],
    summary="Get a plain-English business summary of the query results",
)
def narrate(request: QuestionRequest):
    """
    **Mode 3 — NARRATE**

    Executes the query and returns both the raw results **and** a
    plain-English paragraph suitable for business stakeholders — no SQL
    or technical jargon.

    **Example:**
    - Question: *"What's the revenue breakdown by product category?"*
    - Response includes: rows + *"Electronics leads with $42,300 in revenue,
      representing 38% of total sales. Clothing follows at $21,100..."*
    """
    return _handle_query(request.question, QueryMode.NARRATE)


# ---------------------------------------------------------------------------
# Run directly: python text_to_query/text_to_query.py
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(
        'text_to_query.text_to_query:app',
        host='127.0.0.1',
        port=8000,
        reload=True,
    )
