"""Local Snowflake practice — no Snowflake account needed.

Two approaches:
1. fakesnow:   Snowflake SQL dialect on top of DuckDB
2. snowpark local testing: real Snowpark API on DuckDB

Run: .venv/bin/python examples.py
"""

# ---- 1. fakesnow: Snowflake-flavored SQL ----
import fakesnow


def demo_fakesnow():
    # db_path is a DIRECTORY; each database gets its own .duckdb file
    fs = fakesnow.FakeSnow(db_path="fakesnow")
    con = fs.connect()
    cur = con.cursor()

    cur.execute("CREATE DATABASE IF NOT EXISTS LAB")
    cur.execute("USE DATABASE LAB")
    cur.execute("CREATE SCHEMA IF NOT EXISTS WH")
    cur.execute(
        "CREATE OR REPLACE TABLE WH.orders AS "
        "SELECT 1 AS id, 'alice'::VARCHAR AS name, 99.5::NUMBER(10,2) AS amount"
    )
    # Snowflake syntax: :: casts, || concat, information_schema, QUALIFY...
    cur.execute("""
        SELECT name, amount,
               IFF(amount > 50, 'big', 'small') AS bucket,
               current_date() AS today
        FROM WH.orders
    """)
    for row in cur.fetchall():
        print("fakesnow row:", row)

    con.close()


# ---- 2. Snowpark local testing session ----

def demo_snowpark():
    from snowflake.snowpark import Session
    from snowflake.snowpark.functions import col, concat, lit

    # Runs entirely on DuckDB, but the API is the real Snowpark API
    session = Session.builder.config("local_testing", True).create()

    df = session.create_dataframe(
        [("alice", 1), ("bob", 2), ("carol", 3)],
        schema=["name", "id"],
    )
    df = (
        df.filter(col("id") > 1)
          .with_column("greeting", concat(col("name"), lit("_hi")))
          .order_by(col("id"))
    )
    print("snowpark rows:", df.collect())

    session.close()


if __name__ == "__main__":
    demo_fakesnow()
    demo_snowpark()
