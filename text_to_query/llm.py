"""
llm.py
------
LLM client that converts natural-language questions into PostgreSQL queries
and narrates query results in plain English.

Default provider: Groq (fast, free tier available)
  .env: GROQ_API_KEY=gsk_...
        LLM_MODEL=llama-3.1-8b-instant   (optional, this is the default)

Alternative (OpenAI or any OpenAI-compatible provider):
  .env: LLM_API_KEY=sk-...
        LLM_BASE_URL=https://api.openai.com/v1
        LLM_MODEL=gpt-4o-mini

Priority: GROQ_API_KEY > LLM_API_KEY
"""

import json
import os
import re

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

SQL_SYSTEM_PROMPT = """
You are an expert PostgreSQL data analyst.
Convert the user's natural-language question into a single, valid PostgreSQL SELECT query.

CRITICAL RULE — READ THIS FIRST:
DO NOT add any LIMIT clause unless the user's question explicitly contains a number
(e.g. "top 5", "first 10", "3 customers"). If the question does not mention a specific
number of rows, omit LIMIT entirely and return ALL matching rows.
NEVER use LIMIT 1 just because the question uses "which", "the most", "the highest", etc.

PostgreSQL database schema:

  customers   (id SERIAL PK, name VARCHAR(100), email VARCHAR(150) UNIQUE,
               city VARCHAR(80), age SMALLINT, segment VARCHAR(20))
               -- segment values: 'Consumer', 'Corporate', 'Home Office', 'Small Business'

  products    (id SERIAL PK, name VARCHAR(150), category VARCHAR(60),
               unit_price NUMERIC(10,2), stock_quantity INTEGER)

  orders      (id SERIAL PK, customer_id INTEGER FK->customers.id,
               order_date DATE, status VARCHAR(20), total_amount NUMERIC(12,2))
               -- status values: 'pending', 'processing', 'shipped', 'delivered', 'cancelled'

  order_items (id SERIAL PK, order_id INTEGER FK->orders.id,
               product_id INTEGER FK->products.id,
               quantity SMALLINT, unit_price NUMERIC(10,2), discount NUMERIC(5,2))

Alias conventions - use EXACTLY these aliases, always:
  customers   -> cust
  products    -> prod
  orders      -> ord
  order_items -> oi

Example of a correct multi-table join:
  SELECT prod.category, SUM(oi.quantity * prod.unit_price) AS total_revenue
  FROM products prod
  JOIN order_items oi ON prod.id = oi.product_id
  JOIN orders ord     ON oi.order_id = ord.id
  GROUP BY prod.category
  ORDER BY total_revenue DESC

Additional rules:
- Return ONLY the raw SQL - no markdown fences, no explanation, no semicolon at the end.
- Use EXACTLY the alias conventions defined above. Never deviate.
- For "at least N" / "more than N" on aggregates, use HAVING (e.g. HAVING COUNT(*) >= 50).
- For ranking questions ("most", "highest", "ranked"), ORDER BY the metric DESC — no LIMIT unless user specifies N.
- Use ILIKE for case-insensitive text filters.
- Always include meaningful column aliases in aggregations (e.g. AS total_revenue, AS customer_count).
""".strip()

NARRATE_SYSTEM_PROMPT = """
You are a senior business analyst presenting data insights to executives.
Given a question, the SQL that was run, and the query results, write 2–4 concise sentences
in plain English that highlight the key findings.
Be specific: include actual numbers, names, and percentages from the data.
Do not mention SQL, tables, or technical terms.
""".strip()


# ---------------------------------------------------------------------------
# Client factory — lazily initialised once
# ---------------------------------------------------------------------------

_client: OpenAI | None = None

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "llama-3.1-8b-instant"


def _get_client() -> OpenAI:
    """
    Build the OpenAI-compatible client.
    Priority: GROQ_API_KEY (Groq) > LLM_API_KEY + LLM_BASE_URL (custom/OpenAI).
    """
    global _client
    if _client is None:
        groq_key = os.getenv("GROQ_API_KEY")
        if groq_key:
            # Default path — use Groq
            _client = OpenAI(api_key=groq_key, base_url=GROQ_BASE_URL)
        else:
            # Fallback — use LLM_API_KEY + optional LLM_BASE_URL
            api_key  = os.getenv("LLM_API_KEY")
            base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
            if not api_key:
                raise EnvironmentError(
                    "No LLM API key found. Set one of the following in your .env:\n"
                    "  GROQ_API_KEY=gsk_...          (Groq — recommended)\n"
                    "  LLM_API_KEY=sk-...            (OpenAI or other)"
                )
            _client = OpenAI(api_key=api_key, base_url=base_url)
    return _client


def _model() -> str:
    """Return the configured model, defaulting to Groq's llama-3.1-8b-instant."""
    # If GROQ_API_KEY is active and no override, use Groq's default model
    if os.getenv("GROQ_API_KEY") and not os.getenv("LLM_MODEL"):
        return GROQ_DEFAULT_MODEL
    return os.getenv("LLM_MODEL", GROQ_DEFAULT_MODEL)


def _clean_sql(raw: str) -> str:
    """Strip markdown fences, trailing semicolons, and spurious LIMIT 1 the LLM might add."""
    # Remove opening code fence (```sql or ```)
    raw = re.sub(r"```(?:sql)?", "", raw, flags=re.IGNORECASE).strip()
    # Remove closing code fence
    raw = re.sub(r"```", "", raw).strip()
    # Remove trailing semicolon
    raw = raw.rstrip(";").strip()
    # Remove spurious LIMIT 1 added by the LLM at the end of the query
    # Only strip it — if the user explicitly asked for "top 1" the prompt would say LIMIT 1
    # and we still honour it. This removes the default/unwanted LIMIT 1.
    raw = re.sub(r"\bLIMIT\s+1\s*$", "", raw, flags=re.IGNORECASE).strip()
    return raw


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_sql(question: str) -> str:
    """
    Convert a natural-language question to a PostgreSQL SELECT query.

    Parameters
    ----------
    question : str
        The user's plain-English question.

    Returns
    -------
    str
        A clean SQL SELECT statement ready to execute.
    """
    client = _get_client()
    response = client.chat.completions.create(
        model=_model(),
        messages=[
            {"role": "system", "content": SQL_SYSTEM_PROMPT},
            {"role": "user",   "content": question},
        ],
        temperature=0,      # deterministic SQL
        max_tokens=512,
    )
    raw_sql = response.choices[0].message.content or ""
    return _clean_sql(raw_sql)


def narrate_results(question: str, sql: str, results: list[dict]) -> str:
    """
    Produce a plain-English business narrative from query results.

    Parameters
    ----------
    question : str
        The original user question.
    sql : str
        The SQL that was executed.
    results : list[dict]
        The rows returned by the query (max 20 passed to the LLM).

    Returns
    -------
    str
        A 2–4 sentence business narrative.
    """
    client = _get_client()

    # Truncate large result sets to avoid huge prompts
    sample = results[:20]
    user_content = (
        f"Question: {question}\n\n"
        f"SQL executed:\n{sql}\n\n"
        f"Results ({len(results)} rows total, showing up to 20):\n"
        f"{json.dumps(sample, indent=2, default=str)}"
    )

    response = client.chat.completions.create(
        model=_model(),
        messages=[
            {"role": "system", "content": NARRATE_SYSTEM_PROMPT},
            {"role": "user",   "content": user_content},
        ],
        temperature=0.3,
        max_tokens=300,
    )
    return (response.choices[0].message.content or "").strip()
