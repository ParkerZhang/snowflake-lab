"""ETL job logic. Every function takes a DB-API connection so tests can
inject a fakesnow (Snowflake-emulated) connection and prod can inject a real
snowflake-connector connection. Same seam as a Mockito-mocked collaborator."""
from __future__ import annotations

import csv
from pathlib import Path


def extract_csv(landing_dir: Path) -> list[dict]:
    """Simulates pulling files from an external stage / S3."""
    rows = []
    for path in sorted(landing_dir.glob("*.csv")):
        with path.open() as f:
            rows.extend(csv.DictReader(f))
    return rows


def stage_and_load(cur, rows: list[dict], stage: str, table: str) -> int:
    """PUT-like flow: materialize rows as a file, then COPY INTO."""
    import tempfile, os
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        w = csv.DictWriter(f, fieldnames=["id", "name", "amt"])
        w.writeheader()
        w.writerows(rows)
        tmp = f.name
    try:
        cur.execute(f"PUT file://{tmp} @{stage} AUTO_COMPRESS=FALSE OVERWRITE=TRUE")
        cur.execute(
            f"COPY INTO {table} FROM @{stage} "
            "FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1)"
        )
    finally:
        os.unlink(tmp)
    cur.execute(f"SELECT COUNT(*) FROM {table}")
    return cur.fetchone()[0]


def run_daily_load(cur, landing_dir: Path, notifier=None) -> dict:
    """Full mini-pipeline: extract -> stage -> raw table -> mart table.

    `notifier` is an injected collaborator (like a Mockito mock target):
    any object with .send(str) works — Slack webhook client, email sender,
    or a unittest.mock.Mock in tests.
    """
    rows = extract_csv(landing_dir)
    if not rows:
        if notifier:
            notifier.send("ETL skipped: no input files")
        return {"rows_extracted": 0, "rows_loaded": 0, "summary": []}

    cur.execute("CREATE SCHEMA IF NOT EXISTS ETL")
    cur.execute(
        "CREATE TABLE IF NOT EXISTS ETL.raw_orders "
        "(id NUMBER, name VARCHAR, amt NUMBER)"
    )
    # OR REPLACE gives a clean stage (REMOVE @stage isn't supported by fakesnow)
    cur.execute("CREATE OR REPLACE STAGE ETL.landing")
    cur.execute("TRUNCATE TABLE ETL.raw_orders")

    loaded = stage_and_load(cur, rows, "ETL.landing", "ETL.raw_orders")

    cur.execute("""
        CREATE OR REPLACE TABLE ETL.daily_summary AS
        SELECT name,
               COUNT(*)        AS order_count,
               SUM(amt)         AS total_amt,
               MAX(amt)         AS max_amt
        FROM ETL.raw_orders
        GROUP BY name
    """)
    cur.execute("SELECT name, order_count, total_amt, max_amt FROM ETL.daily_summary ORDER BY name")
    summary = [tuple(r) for r in cur.fetchall()]
    if notifier:
        notifier.send(f"ETL done: {loaded} rows loaded, {len(summary)} groups")
    return {"rows_extracted": len(rows), "rows_loaded": loaded, "summary": summary}


def download_from_s3(bucket: str, key: str, dest: Path) -> Path:
    """Real-world extract step. In tests, moto's mock_aws fakes S3."""
    import boto3
    boto3.client("s3").download_file(bucket, key, str(dest))
    return dest
