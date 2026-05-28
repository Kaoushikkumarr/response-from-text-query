# Response from Text Query

> Query your PostgreSQL database using plain English — no SQL knowledge required.

This project exposes a **FastAPI** service that accepts natural-language questions, converts them to PostgreSQL queries using an LLM (Groq by default), and returns results in three different modes.

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Project Structure](#project-structure)
- [Setup](#setup)
  - [1. Clone the repository](#1-clone-the-repository)
  - [2. Create & activate a virtual environment](#2-create--activate-a-virtual-environment)
  - [3. Install dependencies](#3-install-dependencies)
  - [4. Configure environment variables](#4-configure-environment-variables)
  - [5. Run database migrations](#5-run-database-migrations)
  - [6. Seed the database (optional)](#6-seed-the-database-optional)
- [Start the API server](#start-the-api-server)
- [API Modes](#api-modes)
- [API Endpoints](#api-endpoints)
- [Making changes to the database schema](#making-changes-to-the-database-schema)
- [Useful commands](#useful-commands)

---

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | >= 3.10 | |
| uv | latest | [Install uv](https://docs.astral.sh/uv/getting-started/installation/) |
| PostgreSQL | >= 14 | Running locally or remotely |
| Groq API Key | — | Free at [console.groq.com](https://console.groq.com/keys) |

---

## Project Structure

```
response-from-text-query/
├── text_to_query/
│   ├── __init__.py
│   ├── text_to_query.py   # FastAPI application & endpoints
│   ├── llm.py             # LLM client (NL → SQL, narration)
│   └── schemas.py         # Pydantic request/response models
├── migrations/
│   └── 001_initial_schema.sql   # Initial table definitions
├── db_connection.py       # PostgreSQL connection helper
├── models.py              # Table DDL + create_all() / drop_all()
├── migrate.py             # Migration runner
├── seed.py                # Fake data generator
├── pyproject.toml         # Project metadata & dependencies
└── .env                   # Environment variables (not committed)
```

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/Kaoushikkumarr/response-from-text-query.git
cd response-from-text-query
```

### 2. Create & activate a virtual environment

```powershell
# Create the virtual environment
uv venv

# Activate it (Windows PowerShell)
.\.venv\Scripts\activate
```

### 3. Install dependencies

```powershell
uv pip install -e .
```

### 4. Configure environment variables

Create a `.env` file in the project root (or edit the existing one):

```env
# PostgreSQL connection
DATABASE_URL=postgresql://postgres:yourpassword@localhost:5432/your_db_name

# LLM — Groq (default, recommended)
GROQ_API_KEY=gsk_your_groq_key_here
LLM_MODEL=llama-3.1-8b-instant

# Alternative: OpenAI or any OpenAI-compatible provider
# LLM_API_KEY=sk-your_openai_key_here
# LLM_BASE_URL=https://api.openai.com/v1
# LLM_MODEL=gpt-4o-mini
```

> **LLM key priority:** `GROQ_API_KEY` is used first. If absent, the code falls back to `LLM_API_KEY` + `LLM_BASE_URL`.

### 5. Run database migrations

This creates all four tables (`customers`, `products`, `orders`, `order_items`) in your database:

```powershell
uv run migrate.py
```

Check migration status at any time:

```powershell
uv run migrate.py --status
```

### 6. Seed the database (optional)

Populate tables with realistic fake data using [Faker](https://faker.readthedocs.io/):

```powershell
# Default: 100 customers, 50 products, 200 orders
uv run seed.py

# Custom counts
uv run seed.py --customers 500 --products 100 --orders 1000

# Wipe all data and re-seed fresh
uv run seed.py --reset
```

---

## Start the API server

```powershell
# Short form (recommended)
uv run text_to_query/text_to_query.py

# Or explicitly via uvicorn — both are identical
uv run uvicorn text_to_query.text_to_query:app --reload --port 8000
```

Once running, open:

| Interface | URL |
|---|---|
| **Swagger UI** | http://127.0.0.1:8000/docs |
| **ReDoc** | http://127.0.0.1:8000/redoc |
| **Health check** | http://127.0.0.1:8000/health |

---

## API Modes

### Mode 1 — SELECT AI
Ask a question in plain English. The API generates SQL and executes it, returning the result rows as JSON.

**Example:**
```json
POST /select-ai
{ "question": "What are the top 5 selling product categories?" }
```

### Mode 2 — SHOWSQL
Returns the generated SQL **without executing it**. Useful for learning, verifying intent, or debugging unexpected results.

**Example:**
```json
POST /showsql
{ "question": "Which customers have spent more than $500 in total?" }
```

### Mode 3 — NARRATE
Executes the query and returns a plain-English **business summary** of the results — suitable for non-technical stakeholders.

**Example:**
```json
POST /narrate
{ "question": "What is the revenue breakdown by product category?" }
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/select-ai` | Mode 1 — execute query, return rows |
| `POST` | `/showsql` | Mode 2 — return generated SQL only |
| `POST` | `/narrate` | Mode 3 — return plain-English summary |
| `POST` | `/query` | Unified endpoint — pass `mode` in body |
| `GET` | `/query?question=...&mode=...` | Same as above via URL params |
| `GET` | `/health` | Database connectivity check |

**Unified endpoint body:**
```json
{
  "question": "Which city has the most customers?",
  "mode": "SELECT_AI"
}
```
`mode` values: `SELECT_AI` | `SHOWSQL` | `NARRATE`

---

## Making changes to the database schema

**Never edit an existing migration file.** Always add a new one:

**Step 1** — Create a new numbered SQL file in `migrations/`:

```
migrations/
  001_initial_schema.sql      ← already applied, do not edit
  002_add_phone_to_customers.sql   ← your new change
```

**Step 2** — Write your `ALTER` statement in the new file:

```sql
-- migrations/002_add_phone_to_customers.sql
ALTER TABLE customers ADD COLUMN phone VARCHAR(20);
```

**Step 3** — Apply it:

```powershell
uv run migrate.py
```

The runner skips already-applied migrations and only executes the new one.

---

## Useful commands

```powershell
# Install / reinstall all dependencies
uv pip install -e .

# Apply pending migrations
uv run migrate.py

# Check migration status
uv run migrate.py --status

# Preview migrations without running them
uv run migrate.py --dry-run

# Seed with fake data
uv run seed.py

# Seed with custom counts
uv run seed.py --customers 500 --products 100 --orders 1000

# Wipe and re-seed
uv run seed.py --reset

# Start the API server (short form)
uv run text_to_query/text_to_query.py

# Or via uvicorn directly
uv run uvicorn text_to_query.text_to_query:app --reload --port 8000

# Test DB connection
uv run python db_connection.py
```
