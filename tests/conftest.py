import fakesnow
import pytest


@pytest.fixture()
def sf_conn(tmp_path):
    """Fresh fakesnow-backed connection per test — the 'mock' of Snowflake.
    db_path=None gives an in-memory DuckDB per session."""
    db_dir = tmp_path / "sf"
    db_dir.mkdir()
    fs = fakesnow.FakeSnow(db_path=str(db_dir))
    con = fs.connect()
    cur = con.cursor()
    cur.execute("CREATE DATABASE IF NOT EXISTS TESTDB")
    cur.execute("USE DATABASE TESTDB")
    yield con
    con.close()
