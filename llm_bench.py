"""Benchmark small local LLMs for text classification (KDnuggets article).

Zero-shot and few-shot classification over Ollama models, comparing
accuracy + latency. Requires: ollama serve running, models pulled,
scikit-ollama, scikit-learn.

Run: .venv/bin/python llm_bench.py [model ...]
"""
import sys
import time

import pandas as pd
from sklearn.metrics import accuracy_score
from skollama.models.ollama.classification.zero_shot import ZeroShotOllamaClassifier
from skollama.models.ollama.classification.few_shot import FewShotOllamaClassifier

X_test = [
    "New zero-day exploit found in popular web browser",
    "Company X releases a 1-billion parameter open-weight model",
    "Next-gen silicon promises 50% better battery life",
    "Ransomware gang demands $5M from healthcare provider",
    "New local runtime environment launched for offline inference",
]
y_test = ["Security", "AI", "Hardware", "Security", "AI"]

X_train = [
    "Malware infects thousands of IoT devices",
    "Startup builds neural network for edge devices",
    "New GPU architecture revealed",
]
y_train = ["Security", "AI", "Hardware"]

CATEGORIES = ["Security", "AI", "Hardware"]


def bench_zero_shot(model_name, options=None):
    clf = ZeroShotOllamaClassifier(model=model_name, categories=CATEGORIES, options=options or {})
    start = time.time()
    try:
        clf.fit(None, CATEGORIES)
        preds = clf.predict(X_test)
        acc = accuracy_score(y_test, preds)
        err = ""
    except Exception as e:
        acc, err = 0.0, f"{type(e).__name__}: {e}"
    return acc, time.time() - start, preds if not err else err


def bench_few_shot(model_name, options=None):
    clf = FewShotOllamaClassifier(model=model_name, options=options or {"num_ctx": 4096})
    start = time.time()
    try:
        clf.fit(X_train, y_train)
        preds = clf.predict(X_test)
        acc = accuracy_score(y_test, preds)
        err = ""
    except Exception as e:
        acc, err = 0.0, f"{type(e).__name__}: {e}"
    return acc, time.time() - start, preds if not err else err


def main():
    models = sys.argv[1:] or ["llama3.2:1b"]
    rows = []
    for m in models:
        opts = {"num_predict": 5, "num_ctx": 2048} if "phi3" in m else {}
        acc, lat, detail = bench_zero_shot(m, opts)
        rows.append({"model": m, "mode": "zero-shot", "acc": acc,
                     "secs": round(lat, 1), "detail": detail})
        print(f"{m} zero-shot: acc={acc:.2f} time={lat:.1f}s")

        fopts = {"num_predict": 10, "num_ctx": 4096}
        acc, lat, detail = bench_few_shot(m, fopts)
        rows.append({"model": m, "mode": "few-shot", "acc": acc,
                     "secs": round(lat, 1), "detail": detail})
        print(f"{m} few-shot:   acc={acc:.2f} time={lat:.1f}s")

    print("\n", pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
