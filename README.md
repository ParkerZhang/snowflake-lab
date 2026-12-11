# snowflake-lab

Practice Snowflake ETL **without a Snowflake account** — everything runs locally
on DuckDB via [fakesnow](https://github.com/tekumara/fakesnow), plus local LLMs
via [Ollama](https://ollama.com).

## What's inside

| Piece | What it does |
|---|---|
| `etl/jobs.py` | Batch load: extract CSV → `PUT @stage` → `COPY INTO` → mart table |
| `etl/incremental.py` | Incremental load: stage → `COPY INTO` → `MERGE` upsert + `information_schema` discovery |
| `etl/classify.py` | LLM-in-the-loop ETL: land raw text → classify with a local Ollama model → load labels |
| `tests/` | pytest suite — fakesnow connection fixture, Mockito-style collaborator mocks, moto for S3, live-Ollama tests that auto-skip |
| `llm_bench.py` | Benchmark small local LLMs (llama3.2:1b, qwen2.5:1.5b, phi3:mini) for text classification |
| `examples.py` | Snowpark local-testing + fakesnow SQL demos |

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install duckdb 'snowflake-connector-python' 'snowflake-snowpark-python[local]' fakesnow 'fakesnow[server]' pytest moto boto3 scikit-learn scikit-ollama pandas
```

## Run the tests

```bash
.venv/bin/python -m pytest tests -q
```

## Use the `snow` CLI against the fake server

```bash
# terminal 1 — start the emulated Snowflake SQL API
.venv/bin/fakesnow -s -p 64616 -d ./fakesnow-db

# terminal 2
snow sql -c fakesnow -q "select current_date()"
```

Connection lives in `~/.snowflake/config.toml` (host `127.0.0.1:64616`, `protocol = "http"`).

## Local LLMs

```bash
ollama pull qwen2.5:1.5b   # best accuracy/latency trade-off in benchmarks
.venv/bin/python llm_bench.py llama3.2:1b qwen2.5:1.5b phi3:mini
```

## Known fakesnow gaps

`REMOVE @stage`, `DROP STAGE`, warehouses, tasks, streams, and real external
S3 stages aren't emulated — use `CREATE OR REPLACE STAGE` for cleanup.
