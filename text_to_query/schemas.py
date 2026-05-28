"""
schemas.py
----------
Pydantic request / response models shared across all endpoints.
"""

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class QueryMode(str, Enum):
    SELECT_AI = "SELECT_AI"   # NL → SQL → execute → return rows
    SHOWSQL   = "SHOWSQL"     # NL → SQL only (no execution)
    NARRATE   = "NARRATE"     # NL → SQL → execute → plain-English summary


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

class QueryRequest(BaseModel):
    """Used by the unified POST /query endpoint."""
    question: str = Field(
        ...,
        description="Natural language question about the data.",
        examples=["Which city has the most customers?"],
    )
    mode: QueryMode = Field(
        QueryMode.SELECT_AI,
        description=(
            "SELECT_AI – execute the query and return rows; "
            "SHOWSQL – return the generated SQL without executing; "
            "NARRATE – return a plain-English business summary."
        ),
    )


class QuestionRequest(BaseModel):
    """Minimal body used by the dedicated mode endpoints."""
    question: str = Field(
        ...,
        description="Natural language question about the data.",
        examples=["What are the top 5 selling product categories?"],
    )


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class QueryResponse(BaseModel):
    mode: str                              = Field(..., description="Mode that was used.")
    question: str                          = Field(..., description="Original question.")
    sql: Optional[str]                     = Field(None,  description="Generated SQL (all modes).")
    results: Optional[list[dict[str, Any]]]= Field(None,  description="Query rows (SELECT_AI / NARRATE).")
    row_count: Optional[int]               = Field(None,  description="Number of rows returned.")
    narrative: Optional[str]               = Field(None,  description="Plain-English summary (NARRATE only).")
    error: Optional[str]                   = Field(None,  description="Error message if something went wrong.")
