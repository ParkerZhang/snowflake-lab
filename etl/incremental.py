"""Incremental load pattern: stage incoming rows, then MERGE into target.

This is the classic Snowflake ELT idiom — land changes cheaply with COPY INTO,
then let the warehouse do the upsert. Same code runs against fakesnow in
tests and a real account in prod (only the connection differs)."""
from __future__ import annotations

import csv
import os
import tempfile
from pathlib import Path


def _rows_to_csv(rows: list[dict], path: Path) -> Path:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "name", "amt"])
        w.writeheader()
        w.writerows(rows)
    return path


def stage_rows(cur, rows: list[dict], stage: str) -> str:
    """PUT rows into a stage as CSV; returns the staged file name."""
    tmp = Path(tempfile.mkdtemp()) / "batch.csv"
    _rows_to_csv(rows, tmp)
    cur.execute(
        f"PUT file://{tmp} @{stage} AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
    )
    return tmp.name


def merge_orders(cur, rows: list[dict]) -> dict:
    """Upsert `rows` into ETL.orders on id. Returns merge stats."""
    if not rows:
        return {"inserted_or_updated": 0}

    cur.execute("CREATE SCHEMA IF NOT EXISTS ETL")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ETL.orders (
            id   NUMBER,
            name VARCHAR,
            amt  NUMBER,
            _loaded_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
        )
    """)
    # staging table holds just the incoming file shape; recreated each run
    cur.execute("""
        CREATE OR REPLACE TABLE ETL.orders_stage (
            id NUMBER, name VARCHAR, amt NUMBER
        )
    """)
    cur.execute("CREATE OR REPLACE STAGE ETL.merge_stage")

    stage_rows(cur, rows, "ETL.merge_stage")
    cur.execute("""
        COPY INTO ETL.orders_stage
        FROM @ETL.merge_stage
        FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1)
        MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
    """)

    cur.execute("""
        MERGE INTO ETL.orders tgt
        USING ETL.orders_stage src
        ON tgt.id = src.id
        WHEN MATCHED AND (tgt.name != src.name OR tgt.amt != src.amt)
            THEN UPDATE SET name = src.name, amt = src.amt
        WHEN NOT MATCHED THEN
            INSERT (id, name, amt) VALUES (src.id, src.name, src.amt)
    """)

    cur.execute("SELECT COUNT(*) FROM ETL.orders")
    total = cur.fetchone()[0]
    return {"target_rows": total}


def discover_tables(cur, schema: str) -> list[str]:
    """information_schema introspection — how ELT frameworks find work."""
    cur.execute(f"""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = '{schema.upper()}'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """)
    return [r[0] for r in cur.fetchall()]
