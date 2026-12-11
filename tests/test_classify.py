import urllib.request

import pytest

from etl.classify import run_classification_load

CATS = ["Security", "AI", "Hardware"]


def fake_classifier(texts, categories, model=None):
    """Deterministic stand-in for the Ollama classifier (the 'mock')."""
    rules = [
        ("ransomware", "Security"), ("exploit", "Security"), ("breach", "Security"),
        ("model", "AI"), ("llm", "AI"), ("neural", "AI"),
        ("chip", "Hardware"), ("gpu", "Hardware"), ("battery", "Hardware"),
    ]
    out = []
    for t in texts:
        tl = t.lower()
        out.append(next((c for k, c in rules if k in tl), categories[0]))
    return out


def _write_docs(landing, rows):
    (landing / "docs.csv").write_text(
        "id,text\n" + "\n".join(f"{i},{t}" for i, t in rows) + "\n"
    )


def test_classification_load_with_mocked_classifier(sf_conn, tmp_path):
    landing = tmp_path / "landing"
    landing.mkdir()
    _write_docs(landing, [
        (1, "ransomware hits hospital"),
        (2, "new llm beats benchmark"),
        (3, "gpu battery life improved"),
    ])

    res = run_classification_load(
        sf_conn.cursor(), landing, CATS, classifier=fake_classifier, model="fake"
    )
    assert res == {"docs": 3, "classified": 3}

    cur = sf_conn.cursor()
    cur.execute("SELECT id, label FROM ETL.labeled_docs ORDER BY id")
    assert cur.fetchall() == [(1, "Security"), (2, "AI"), (3, "Hardware")]

    # raw landing table also populated
    cur.execute("SELECT COUNT(*) FROM ETL.raw_docs")
    assert cur.fetchone()[0] == 3


def test_classification_load_empty(sf_conn, tmp_path):
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "d.csv").write_text("id,text\n")
    res = run_classification_load(
        sf_conn.cursor(), landing, CATS, classifier=fake_classifier
    )
    assert res == {"docs": 0, "classified": 0}


def test_ollama_classifier_live():
    """End-to-end with real Ollama — skipped if the server isn't running."""
    try:
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3)
    except OSError:
        pytest.skip("ollama not running")

    from etl.classify import ollama_classifier
    labels = ollama_classifier(
        ["ransomware attack on bank", "new open-weight model released"],
        CATS, model="qwen2.5:1.5b",
    )
    assert labels == ["Security", "AI"]


def test_classification_load_live_ollama(sf_conn, tmp_path):
    """Full pipeline with real local LLM — skipped without ollama."""
    try:
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3)
    except OSError:
        pytest.skip("ollama not running")

    landing = tmp_path / "landing"
    landing.mkdir()
    _write_docs(landing, [
        (1, "ransomware attack on bank"),
        (2, "new open-weight model released"),
    ])
    res = run_classification_load(
        sf_conn.cursor(), landing, CATS, model="qwen2.5:1.5b"
    )
    assert res["classified"] == 2
    cur = sf_conn.cursor()
    cur.execute("SELECT label FROM ETL.labeled_docs ORDER BY id")
    assert [r[0] for r in cur.fetchall()] == ["Security", "AI"]
