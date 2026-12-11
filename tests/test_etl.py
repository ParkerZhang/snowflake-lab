from pathlib import Path

from etl.jobs import run_daily_load


def test_daily_load(sf_conn, tmp_path):
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "orders.csv").write_text(
        "id,name,amt\n1,alice,10\n2,alice,20\n3,bob,5\n"
    )

    result = run_daily_load(sf_conn.cursor(), landing)

    assert result["rows_extracted"] == 3
    assert result["rows_loaded"] == 3
    assert result["summary"] == [
        ("alice", 2, 30, 20),
        ("bob", 1, 5, 5),
    ]


def test_daily_load_empty(sf_conn, tmp_path):
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "empty.csv").write_text("id,name,amt\n")

    result = run_daily_load(sf_conn.cursor(), landing)
    assert result["rows_loaded"] == 0
