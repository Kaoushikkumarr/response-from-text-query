-- Migration 001: Initial schema
-- Creates all tables for the first time.
-- Run via: python migrate.py

CREATE TABLE IF NOT EXISTS customers (
    id       SERIAL          PRIMARY KEY,
    name     VARCHAR(100)    NOT NULL,
    email    VARCHAR(150)    NOT NULL UNIQUE,
    city     VARCHAR(80)     NOT NULL,
    age      SMALLINT        NOT NULL,
    segment  VARCHAR(20)     NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id             SERIAL           PRIMARY KEY,
    name           VARCHAR(150)     NOT NULL,
    category       VARCHAR(60)      NOT NULL,
    unit_price     NUMERIC(10, 2)   NOT NULL,
    stock_quantity INTEGER          NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id            SERIAL           PRIMARY KEY,
    customer_id   INTEGER          NOT NULL REFERENCES customers(id),
    order_date    DATE             NOT NULL,
    status        VARCHAR(20)      NOT NULL,
    total_amount  NUMERIC(12, 2)   NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id          SERIAL           PRIMARY KEY,
    order_id    INTEGER          NOT NULL REFERENCES orders(id),
    product_id  INTEGER          NOT NULL REFERENCES products(id),
    quantity    SMALLINT         NOT NULL,
    unit_price  NUMERIC(10, 2)   NOT NULL,
    discount    NUMERIC(5, 2)    DEFAULT 0
);
