"""Export a compact, runtime-free nano model (JSON) for mobile/Android inference."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.text_clean import clean_text

DEFAULT_NANO_PATH = Path(__file__).resolve().parent.parent / "android_app" / "app" / "src" / "main" / "assets" / "nano_model.json"


def export_nano_model(
    csv_path: str | Path,
    output_path: str | Path = DEFAULT_NANO_PATH,
    max_features: int = 4000,
    c_value: float = 30.0,
    threshold: float = 0.5,
    min_chars: int = 20,
) -> dict[str, Any]:
    """Train a pruned char_wb TF-IDF + LogisticRegression model and export to compact JSON."""
    texts: list[str] = []
    labels: list[str] = []
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            texts.append(clean_text(row.get("text", "")))
            labels.append(row["label"])

    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, max_features=max_features)),
        ("clf", LogisticRegression(C=c_value, max_iter=3000, class_weight="balanced")),
    ])
    pipe.fit(texts, labels)

    vec = pipe.named_steps["tfidf"]
    clf = pipe.named_steps["clf"]

    payload: dict[str, Any] = {
        "classes": clf.classes_.tolist(),
        "threshold": threshold,
        "min_chars": min_chars,
        "ngram_min": 2,
        "ngram_max": 5,
        "vocab": {k: int(v) for k, v in vec.vocabulary_.items()},
        "idf": [round(float(x), 5) for x in vec.idf_],
        "coef": [[round(float(x), 5) for x in row] for row in clf.coef_],
        "intercept": [round(float(x), 5) for x in clf.intercept_],
    }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return payload


def predict_nano(raw_text: str, model_data: dict[str, Any]) -> tuple[str, float, bool]:
    """Pure-Python reference implementation matching the Kotlin NanoClassifier."""
    cleaned = clean_text(raw_text)
    vocab: dict[str, int] = model_data["vocab"]
    idf: list[float] = model_data["idf"]
    coef: list[list[float]] = model_data["coef"]
    intercept: list[float] = model_data["intercept"]
    classes: list[str] = model_data["classes"]
    n_min = int(model_data["ngram_min"])
    n_max = int(model_data["ngram_max"])

    counts: Counter[int] = Counter()
    for word in cleaned.split():
        padded = f" {word} "
        length = len(padded)
        for n in range(n_min, n_max + 1):
            if length < n:
                continue
            for i in range(length - n + 1):
                gram = padded[i : i + n]
                idx = vocab.get(gram)
                if idx is not None:
                    counts[idx] += 1

    # Sublinear TF-IDF + L2 normalization
    weights: dict[int, float] = {}
    norm_sq = 0.0
    for idx, tf in counts.items():
        w = (1.0 + math.log(tf)) * idf[idx]
        weights[idx] = w
        norm_sq += w * w

    if norm_sq > 0.0:
        inv_norm = 1.0 / math.sqrt(norm_sq)
        for idx in weights:
            weights[idx] *= inv_norm

    logits = []
    for c_idx, b in enumerate(intercept):
        row = coef[c_idx]
        s = b + sum(row[idx] * val for idx, val in weights.items())
        logits.append(s)

    max_logit = max(logits)
    exps = [math.exp(x - max_logit) for x in logits]
    total = sum(exps)
    probs = [e / total for e in exps]

    best_idx = max(range(len(probs)), key=lambda i: probs[i])
    conf = probs[best_idx]
    auto_rename = conf >= float(model_data["threshold"]) and len(cleaned) >= int(model_data["min_chars"])
    return classes[best_idx], conf, auto_rename

