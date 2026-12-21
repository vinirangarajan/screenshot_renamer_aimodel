"""Model loading, local retraining, and end-to-end file prediction."""

from __future__ import annotations

import csv
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.extract import extract_fields
from src.namer import build_name
from src.ocr import get_text_v2
from src.text_clean import clean_text

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "classifier.joblib"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class FilePrediction:
    path: Path
    old_name: str
    label: str
    confidence: float
    auto_rename: bool
    proposed_name: str | None
    fields: dict[str, Any]
    text_preview: str


def load_model(model_path: str | Path = DEFAULT_MODEL_PATH) -> dict[str, Any]:
    """Load the saved classifier bundle (model, threshold, min_chars)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return joblib.load(Path(model_path))


def train_from_csv(
    csv_path: str | Path,
    output_path: str | Path = DEFAULT_MODEL_PATH,
    c_value: float = 30.0,
    threshold: float = 0.5,
    min_chars: int = 20,
) -> dict[str, Any]:
    """Train the char n-gram + LogisticRegression classifier from an OCR CSV."""
    texts: list[str] = []
    labels: list[str] = []
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            texts.append(clean_text(row.get("text", "")))
            labels.append(row["label"])

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ("clf", LogisticRegression(C=c_value, max_iter=3000, class_weight="balanced")),
    ])
    pipeline.fit(texts, labels)

    bundle = {"model": pipeline, "threshold": threshold, "min_chars": min_chars}
    joblib.dump(bundle, Path(output_path))
    return bundle


def predict_file(
    file_path: str | Path,
    bundle: dict[str, Any] | None = None,
    check_collisions: bool = True,
) -> FilePrediction:
    """Run OCR, classification, field extraction, and name building on one image."""
    p = Path(file_path)
    if bundle is None:
        bundle = load_model()

    model = bundle["model"]
    threshold = float(bundle["threshold"])
    min_chars = int(bundle["min_chars"])

    text = get_text_v2(p)
    cleaned = clean_text(text)
    proba = model.predict_proba([cleaned])[0]
    conf = float(proba.max())
    label = str(model.classes_[int(proba.argmax())])
    auto_rename = conf >= threshold and len(cleaned) >= min_chars

    fields = extract_fields(label, text, file_path=p) if auto_rename else {}
    proposed = (
        build_name(label, fields, p.suffix, target_dir=p.parent if check_collisions else None)
        if auto_rename
        else None
    )

    return FilePrediction(
        path=p,
        old_name=p.name,
        label=label,
        confidence=round(conf, 2),
        auto_rename=auto_rename,
        proposed_name=proposed,
        fields=fields,
        text_preview=text[:80].replace("\n", " "),
    )

