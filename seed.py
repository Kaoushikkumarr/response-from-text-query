"""
seed.py
-------
Generates and inserts realistic fake data into all four tables.

Uses:
  - faker  : realistic fake data
  - rich   : progress bars & pretty console output
  - psycopg2.extras.execute_values : fast batch inserts

Usage
-----
    uv run seed.py                  # insert defaults (100 customers, 50 products,
                                    #   200 orders, ~3 items each)
    uv run seed.py --customers 500 --products 100 --orders 1000
    uv run seed.py --reset          # TRUNCATE all tables first, then seed
"""

import argparse
import io
import os
import random
import sys
from datetime import date, timedelta

import psycopg2.extras
from faker import Faker
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

# Force UTF-8 so Rich works on Windows terminals (cp1252 fix)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ── project imports ──────────────────────────────────────────────────────────
sys.path.insert(0, ".")
from db_connection import db_connection

# ── constants ────────────────────────────────────────────────────────────────
fake = Faker("en_US")
console = Console(highlight=False, force_terminal=True)

SEGMENTS   = ["Consumer", "Corporate", "Home Office", "Small Business"]
STATUSES   = ["pending", "processing", "shipped", "delivered", "cancelled"]
CATEGORIES = ["Electronics", "Clothing", "Books", "Home & Kitchen",
              "Sports", "Toys", "Beauty", "Automotive", "Garden", "Food"]

PRODUCT_NAMES = {
    "Electronics":   ["Wireless Earbuds", "Smart Watch", "USB-C Hub", "Portable Charger",
                      "Bluetooth Speaker", "Gaming Mouse", "Mechanical Keyboard", "Webcam HD"],
    "Clothing":      ["Running Shoes", "Denim Jacket", "Cotton T-Shirt", "Yoga Pants",
                      "Winter Coat", "Baseball Cap", "Leather Belt", "Wool Socks"],
    "Books":         ["Python Cookbook", "Clean Code", "Atomic Habits", "The Pragmatic Programmer",
                      "Design Patterns", "Deep Work", "Thinking Fast and Slow", "Dune"],
    "Home & Kitchen":["Air Fryer", "Coffee Maker", "Blender", "Instant Pot",
                      "Non-Stick Pan", "Knife Set", "Cutting Board", "Dish Rack"],
    "Sports":        ["Yoga Mat", "Resistance Bands", "Jump Rope", "Foam Roller",
                      "Gym Gloves", "Water Bottle", "Protein Shaker", "Dumbbell Set"],
    "Toys":          ["LEGO City Set", "Remote Control Car", "Board Game", "Puzzle 1000pcs",
                      "Action Figure", "Stuffed Animal", "Play-Doh Kit", "Science Kit"],
    "Beauty":        ["Face Serum", "Moisturiser SPF50", "Hair Mask", "Lip Balm",
                      "Eye Cream", "Body Lotion", "Shampoo", "Sunscreen"],
    "Automotive":    ["Car Phone Mount", "Dash Cam", "Jump Starter", "Tyre Inflator",
                      "Seat Cover Set", "Car Vacuum", "Air Freshener", "OBD2 Scanner"],
    "Garden":        ["Garden Hose 50ft", "Pruning Shears", "Compost Bin", "Raised Bed Kit",
                      "Watering Can", "Plant Pot Set", "Soil Tester", "Lawn Sprinkler"],
    "Food":          ["Organic Oats", "Whey Protein", "Matcha Powder", "Almond Butter",
                      "Dark Chocolate", "Chia Seeds", "Coconut Oil", "Honey Raw"],
}


# ── generators ───────────────────────────────────────────────────────────────

def gen_customers(n: int) -> list[tuple]:
    seen_emails: set[str] = set()
    rows = []
    while len(rows) < n:
        email = fake.unique.email()
        if email in seen_emails:
            continue
        seen_emails.add(email)
        rows.append((
            fake.name(),
            email,
            fake.city(),
            random.randint(18, 70),
            random.choice(SEGMENTS),
        ))
    return rows


def gen_products(n: int) -> list[tuple]:
    rows = []
    used: set[str] = set()
    while len(rows) < n:
        category = random.choice(CATEGORIES)
        base_name = random.choice(PRODUCT_NAMES[category])
        # add a suffix so duplicates are rare
        name = f"{fake.company().split()[0]} {base_name}"
        if name in used:
            continue
        used.add(name)
        rows.append((
            name,
            category,
            round(random.uniform(4.99, 899.99), 2),
            random.randint(0, 500),
        ))
    return rows


def gen_orders(n: int, customer_ids: list[int]) -> list[tuple]:
    today = date.today()
    rows = []
    for _ in range(n):
        order_date = today - timedelta(days=random.randint(0, 730))
        rows.append((
            random.choice(customer_ids),
            order_date,
            random.choice(STATUSES),
            0.00,                   # total_amount updated after items are inserted
        ))
    return rows


def gen_order_items(order_ids: list[int],
                    product_rows: list[tuple],
                    product_ids: list[int],
                    items_per_order: int = 3) -> list[tuple]:
    """
    Returns (order_id, product_id, quantity, unit_price, discount)
    and a dict {order_id: total} for back-filling orders.total_amount.
    """
    rows = []
    order_totals: dict[int, float] = {}

    # build a quick price lookup: product_id -> unit_price
    price_map = dict(zip(product_ids, [r[2] for r in product_rows]))

    for oid in order_ids:
        n_items = random.randint(1, items_per_order)
        chosen_pids = random.sample(product_ids, min(n_items, len(product_ids)))
        order_total = 0.0
        for pid in chosen_pids:
            qty      = random.randint(1, 5)
            price    = price_map[pid]
            discount = round(random.choice([0, 0, 0, 5, 10, 15, 20]), 2)
            line     = round(qty * price * (1 - discount / 100), 2)
            order_total += line
            rows.append((oid, pid, qty, price, discount))
        order_totals[oid] = round(order_total, 2)

    return rows, order_totals


# ── main seeder ──────────────────────────────────────────────────────────────

def seed(n_customers: int, n_products: int, n_orders: int, reset: bool):

    with db_connection() as conn:

        if reset:
            console.print("[bold yellow]TRUNCATE[/] all tables (CASCADE) ...", end=" ")
            with conn.cursor() as cur:
                cur.execute("""
                    TRUNCATE order_items, orders, products, customers
                    RESTART IDENTITY CASCADE
                """)
            conn.commit()
            console.print("[bold green]done[/]")

        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:

            # ── customers ──────────────────────────────────────────────────
            task = progress.add_task("Inserting customers ...", total=n_customers)
            customer_rows = gen_customers(n_customers)
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(
                    cur,
                    "INSERT INTO customers (name, email, city, age, segment) VALUES %s RETURNING id",
                    customer_rows,
                    page_size=500,
                )
                customer_ids = [r["id"] for r in cur.fetchall()]
            conn.commit()
            progress.update(task, completed=n_customers)

            # ── products ───────────────────────────────────────────────────
            task = progress.add_task("Inserting products  ...", total=n_products)
            product_rows = gen_products(n_products)
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(
                    cur,
                    "INSERT INTO products (name, category, unit_price, stock_quantity) VALUES %s RETURNING id",
                    product_rows,
                    page_size=500,
                )
                product_ids = [r["id"] for r in cur.fetchall()]
            conn.commit()
            progress.update(task, completed=n_products)

            # ── orders ─────────────────────────────────────────────────────
            task = progress.add_task("Inserting orders    ...", total=n_orders)
            order_rows = gen_orders(n_orders, customer_ids)
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(
                    cur,
                    "INSERT INTO orders (customer_id, order_date, status, total_amount) VALUES %s RETURNING id",
                    order_rows,
                    page_size=500,
                )
                order_ids = [r["id"] for r in cur.fetchall()]
            conn.commit()
            progress.update(task, completed=n_orders)

            # ── order_items + back-fill totals ─────────────────────────────
            n_items_est = n_orders * 3
            task = progress.add_task("Inserting order_items ...", total=n_items_est)
            item_rows, order_totals = gen_order_items(order_ids, product_rows, product_ids)

            with conn.cursor() as cur:
                psycopg2.extras.execute_values(
                    cur,
                    "INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount) VALUES %s",
                    item_rows,
                    page_size=1000,
                )
                # back-fill order totals
                psycopg2.extras.execute_values(
                    cur,
                    "UPDATE orders SET total_amount = data.total FROM (VALUES %s) AS data(id, total) WHERE orders.id = data.id",
                    list(order_totals.items()),
                    page_size=500,
                )
            conn.commit()
            progress.update(task, completed=len(item_rows))

        # ── summary ────────────────────────────────────────────────────────
        console.print()
        console.rule("[bold green] Seeding Complete ")
        console.print(f"  [cyan]Customers   :[/] {n_customers}")
        console.print(f"  [cyan]Products    :[/] {n_products}")
        console.print(f"  [cyan]Orders      :[/] {n_orders}")
        console.print(f"  [cyan]Order Items :[/] {len(item_rows)}")
        console.print()


# ── CLI ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the database with fake data")
    parser.add_argument("--customers", type=int, default=100,  help="Number of customers (default: 100)")
    parser.add_argument("--products",  type=int, default=50,   help="Number of products  (default: 50)")
    parser.add_argument("--orders",    type=int, default=200,  help="Number of orders    (default: 200)")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="TRUNCATE all tables before seeding (WARNING: deletes all existing data)",
    )
    args = parser.parse_args()

    seed(
        n_customers=args.customers,
        n_products=args.products,
        n_orders=args.orders,
        reset=args.reset,
    )
