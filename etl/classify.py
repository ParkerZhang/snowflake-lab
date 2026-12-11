"""LLM-in-the-loop ETL: land raw text, classify with a local model, load labels.

Architecture mirrors real Snowflake ELT: cheap SQL does the landing, a Python
step does the AI work, SQL does the final load. The classifier is injected so
tests can mock it (unittest.mock / plain function) while prod uses Ollama.
"""
from __future__ import annotations

import csv
import json
import tempfile
import urllib.request
from pathlib import Path

from etl.jobs import extract_csv, stage_and_load


def ollama_classifier(texts: list[str], categories: list[str],
                      model: str = "qwen2.5:1.5b",
                      base_url: str = "http://localhost:11434") -> list[str]:
    """Zero-shot classify each text into one of `categories` via Ollama."""
    cat_list = ", ".join(categories)
    labels = []
    for text in texts:
        prompt = (
            f"Classify the text into exactly one of: {cat_list}. "
            f"Reply with ONLY the category name.\n\nText: {text}\nCategory:"
        )
        body = json.dumps({
            "model": model, "prompt": prompt, "stream": False,
            "options": {"num_predict": 10, "temperature": 0},
        }).encode()
        req = urllib.request.Request(
            f"{base_url}/api/generate", data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            out = json.load(r)["response"].strip().strip('"').strip(".")
        # match model output back to a known category, case-insensitive
        match = next((c for c in categories if c.lower() in out.lower()), categories[0])
        labels.append(match)
    return labels


def _write_result_csv(rows: list[dict], path: Path) -> Path:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "text", "label"])
        w.writeheader()
        w.writerows(rows)
    return path


def stage_result_rows(cur, rows: list[dict], stage: str) -> None:
    tmp = Path(tempfile.mkdtemp()) / "labeled.csv"
    _write_result_csv(rows, tmp)
    cur.execute(
        f"PUT file://{tmp} @{stage} AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
    )


def run_classification_load(cur, landing_dir: Path, categories: list[str],
                            classifier=ollama_classifier,
                            model: str = "qwen2.5:1.5b") -> dict:
    """extract -> raw_docs table -> LLM classify -> labeled_docs table."""
    docs = [r for r in extract_csv(landing_dir) if r.get("text", "").strip()]
    if not docs:
        return {"docs": 0, "classified": 0}

    # normalize incoming rows to id/text
    rows = [{"id": d.get("id", i), "text": d["text"]} for i, d in enumerate(docs)]

    cur.execute("CREATE SCHEMA IF NOT EXISTS ETL")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ETL.raw_docs (
            id NUMBER, text VARCHAR
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ETL.labeled_docs (
            id NUMBER, text VARCHAR, label VARCHAR
        )
    """)
    cur.execute("TRUNCATE TABLE ETL.raw_docs")
    cur.execute("CREATE OR REPLACE STAGE ETL.doc_stage")

    # land raw docs via stage + COPY INTO (same as batch load)
    tmp = Path(tempfile.mkdtemp()) / "docs.csv"
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "text"])
        w.writeheader()
        w.writerows(rows)
    cur.execute(f"PUT file://{tmp} @ETL.doc_stage AUTO_COMPRESS=FALSE OVERWRITE=TRUE")
    cur.execute("""
        COPY INTO ETL.raw_docs FROM @ETL.doc_stage
        FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1)
        MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
    """)

    # AI step: classify in Python (this is where a real pipeline calls a model)
    labels = classifier([r["text"] for r in rows], categories, model=model)
    labeled = [{**r, "label": lab} for r, lab in zip(rows, labels)]

    cur.execute("TRUNCATE TABLE ETL.labeled_docs")
    cur.execute("CREATE OR REPLACE STAGE ETL.label_stage")
    stage_result_rows(cur, labeled, "ETL.label_stage")
    cur.execute("""
        COPY INTO ETL.labeled_docs FROM @ETL.label_stage
        FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1)
        MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
    """)
    return {"docs": len(rows), "classified": len(labeled)}
