"""
models.py
---------
PostgreSQL table definitions translated from the Oracle DDL.
Oracle → PostgreSQL type mapping used:
    NUMBER GENERATED ALWAYS AS IDENTITY  →  SERIAL / BIGSERIAL
    VARCHAR2(n)                          →  VARCHAR(n)
    NUMBER(p, s)                         →  NUMERIC(p, s)
    NUMBER(p)                            →  INTEGER  (for small counts/flags)
    DATE                                 →  DATE
"""

# ---------------------------------------------------------------------------
# Raw DDL strings (PostgreSQL syntax)
# ---------------------------------------------------------------------------

DDL: dict[str, str] = {
    "CUSTOMERS": """
        CREATE TABLE IF NOT EXISTS customers (
            id       SERIAL          PRIMARY KEY,
            name     VARCHAR(100)    NOT NULL,
            email    VARCHAR(150)    NOT NULL UNIQUE,
            city     VARCHAR(80)     NOT NULL,
            age      SMALLINT        NOT NULL,
            segment  VARCHAR(20)     NOT NULL
        )
    """,

    "PRODUCTS": """
        CREATE TABLE IF NOT EXISTS products (
            id             SERIAL           PRIMARY KEY,
            name           VARCHAR(150)     NOT NULL,
            category       VARCHAR(60)      NOT NULL,
            unit_price     NUMERIC(10, 2)   NOT NULL,
            stock_quantity INTEGER          NOT NULL
        )
    """,

    "ORDERS": """
        CREATE TABLE IF NOT EXISTS orders (
            id            SERIAL           PRIMARY KEY,
            customer_id   INTEGER          NOT NULL REFERENCES customers(id),
            order_date    DATE             NOT NULL,
            status        VARCHAR(20)      NOT NULL,
            total_amount  NUMERIC(12, 2)   NOT NULL
        )
    """,

    "ORDER_ITEMS": """
        CREATE TABLE IF NOT EXISTS order_items (
            id          SERIAL           PRIMARY KEY,
            order_id    INTEGER          NOT NULL REFERENCES orders(id),
            product_id  INTEGER          NOT NULL REFERENCES products(id),
            quantity    SMALLINT         NOT NULL,
            unit_price  NUMERIC(10, 2)   NOT NULL,
            discount    NUMERIC(5, 2)    DEFAULT 0
        )
    """,
}

# Creation order matters — parent tables must exist before child tables.
CREATION_ORDER: list[str] = ["CUSTOMERS", "PRODUCTS", "ORDERS", "ORDER_ITEMS"]


def create_all(conn) -> None:
    """
    Create all tables in the correct order (parents before children).

    Parameters
    ----------
    conn : psycopg2 connection
        An active database connection obtained from db_connection.get_connection().
    """
    with conn.cursor() as cur:
        for table_key in CREATION_ORDER:
            cur.execute(DDL[table_key])
        conn.commit()
    print("✅  All tables created (or already exist).")


def drop_all(conn) -> None:
    """
    Drop all tables in reverse order (children before parents).
    USE WITH CAUTION — this will permanently delete all data.

    Parameters
    ----------
    conn : psycopg2 connection
        An active database connection obtained from db_connection.get_connection().
    """
    tables = list(reversed(CREATION_ORDER))
    with conn.cursor() as cur:
        for table_key in tables:
            table_name = table_key.lower()
            cur.execute(f"DROP TABLE IF EXISTS {table_name} CASCADE")
        conn.commit()
    print("🗑️   All tables dropped.")
