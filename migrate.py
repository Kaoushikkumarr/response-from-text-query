"""
migrate.py
----------
Lightweight database migration runner for raw psycopg2 projects.

Note: stdout is forced to UTF-8 so the runner works on Windows terminals.

How it works
------------
1. On first run it creates a `schema_migrations` table to track applied migrations.
2. It scans the `migrations/` folder for *.sql files, sorted numerically.
3. Any file NOT yet recorded in `schema_migrations` is executed in order.
4. Already-applied migrations are skipped — safe to run multiple times.

Usage
-----
    # Apply all pending migrations
    python migrate.py

    # Preview what would be applied without touching the DB
    python migrate.py --dry-run

    # List applied migrations
    python migrate.py --status
"""

import argparse
import io
import os
import sys

# Force UTF-8 on Windows so unicode chars print correctly
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_conn():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        sys.exit("[ERROR] DATABASE_URL not set in .env")
    return psycopg2.connect(db_url, cursor_factory=psycopg2.extras.RealDictCursor)


def _ensure_migrations_table(cur):
    """Create the tracking table if it doesn't exist yet."""
    cur.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id          SERIAL       PRIMARY KEY,
            filename    VARCHAR(255) NOT NULL UNIQUE,
            applied_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
        )
    """)


def _applied_migrations(cur) -> set[str]:
    cur.execute("SELECT filename FROM schema_migrations ORDER BY filename")
    return {row["filename"] for row in cur.fetchall()}


def _all_migration_files() -> list[Path]:
    if not MIGRATIONS_DIR.exists():
        sys.exit(f"[ERROR] migrations/ directory not found at {MIGRATIONS_DIR}")
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    return files


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def migrate(dry_run: bool = False):
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            _ensure_migrations_table(cur)
            conn.commit()

            applied = _applied_migrations(cur)
            pending = [f for f in _all_migration_files() if f.name not in applied]

            if not pending:
                print("[OK] All migrations are up to date. Nothing to apply.")
                return

            for sql_file in pending:
                sql = sql_file.read_text(encoding="utf-8")
                print(f"{'[DRY RUN] ' if dry_run else ''}[>>] Applying {sql_file.name} ...")

                if not dry_run:
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO schema_migrations (filename, applied_at) VALUES (%s, %s)",
                        (sql_file.name, datetime.now(timezone.utc)),
                    )
                    conn.commit()
                    print(f"   [OK] {sql_file.name} applied.")

            if dry_run:
                print("\n[DRY RUN] No changes were made to the database.")
    except Exception as exc:
        conn.rollback()
        print(f"[ERROR] Migration failed: {exc}")
        raise
    finally:
        conn.close()


def status():
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            _ensure_migrations_table(cur)
            conn.commit()

            applied = _applied_migrations(cur)
            all_files = _all_migration_files()

            print(f"\n{'FILE':<40}  {'STATUS'}")
            print("-" * 55)
            for f in all_files:
                state = "[applied]" if f.name in applied else "[pending]"
                print(f"{f.name:<40}  {state}")

            pending_count = sum(1 for f in all_files if f.name not in applied)
            print(f"\n{len(all_files)} total  |  {len(applied)} applied  |  {pending_count} pending\n")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run database migrations")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be applied without executing anything",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show which migrations have been applied",
    )
    args = parser.parse_args()

    if args.status:
        status()
    else:
        migrate(dry_run=args.dry_run)
