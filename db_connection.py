"""
db_connection.py
----------------
PostgreSQL connection helper using psycopg2.
Reads DATABASE_URL from the .env file via python-dotenv.

Expected .env format:
    DATABASE_URL=postgresql://user:password@host:port/dbname
"""

import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

# Load variables from .env into the environment (safe to call multiple times)
load_dotenv()


def get_connection() -> psycopg2.extensions.connection:
    """
    Open and return a new psycopg2 connection using DATABASE_URL from .env.

    Returns
    -------
    psycopg2.extensions.connection
        An open database connection. Caller is responsible for closing it.

    Raises
    ------
    EnvironmentError
        If DATABASE_URL is not set in the environment / .env file.
    psycopg2.OperationalError
        If the connection cannot be established (wrong credentials, host, etc.)
    """
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise EnvironmentError(
            "DATABASE_URL is not set. "
            "Add it to your .env file: "
            "DATABASE_URL=postgresql://user:password@host:port/dbname"
        )
    conn = psycopg2.connect(db_url, cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False  # Explicit transaction control
    return conn


@contextmanager
def db_connection():
    """
    Context manager that yields a psycopg2 connection and guarantees
    it is closed after the block exits (even on error).

    Usage
    -----
    from db_connection import db_connection

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM customers")
            rows = cur.fetchall()
    """
    conn = get_connection()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def test_connection() -> None:
    """Quick sanity-check: connect, run a trivial query, print the server version."""
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT version()")
            row = cur.fetchone()
            print(f"✅  Connected to PostgreSQL\n    {row['version']}")


if __name__ == "__main__":
    test_connection()
