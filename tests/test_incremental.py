from etl.incremental import discover_tables, merge_orders


def _orders(*rows):
    return [{"id": i, "name": n, "amt": a} for i, n, a in rows]


def test_merge_inserts_then_updates(sf_conn):
    cur = sf_conn.cursor()
    merge_orders(cur, _orders((1, "alice", 10), (2, "bob", 20)))

    # second batch: update alice, insert carol — classic CDC delta
    merge_orders(cur, _orders((1, "alice", 15), (3, "carol", 7)))

    cur.execute("SELECT id, name, amt FROM ETL.orders ORDER BY id")
    assert cur.fetchall() == [(1, "alice", 15), (2, "bob", 20), (3, "carol", 7)]


def test_merge_is_idempotent(sf_conn):
    cur = sf_conn.cursor()
    batch = _orders((1, "alice", 10))
    merge_orders(cur, batch)
    merge_orders(cur, batch)  # replay same file — must not duplicate
    cur.execute("SELECT COUNT(*) FROM ETL.orders")
    assert cur.fetchone()[0] == 1


def test_merge_empty_batch(sf_conn):
    assert merge_orders(sf_conn.cursor(), []) == {"inserted_or_updated": 0}


def test_information_schema_discovery(sf_conn):
    cur = sf_conn.cursor()
    merge_orders(cur, _orders((1, "a", 1)))

    tables = discover_tables(cur, "ETL")
    assert "ORDERS" in tables
    assert "ORDERS_STAGE" in tables

    cur.execute("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'ETL' AND table_name = 'ORDERS'
        ORDER BY ordinal_position
    """)
    cols = cur.fetchall()
    assert ("ID",) in [(c[0],) for c in cols]
    assert any("NUMBER" in c[1].upper() for c in cols)
