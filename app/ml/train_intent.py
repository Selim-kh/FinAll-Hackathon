"""Train the darija intent classifier: python -m app.ml.train_intent

TF-IDF char 2-5 grams + LogisticRegression -> app/ml/artifacts/intent.joblib (prints the F1 report).
"""
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.ml.gen_darija_dataset import generate

ART = Path(__file__).parent / "artifacts" / "intent.joblib"
MODEL_VERSION = "intent-3"


def build_pipeline() -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1)),
        ("clf", LogisticRegression(C=5, max_iter=2000, class_weight="balanced")),
    ])


def train(report: bool = True) -> Pipeline:
    from app.services.voice import normalize  # same preprocessing as at prediction time (Arabic -> Latin)
    rows = generate()
    X, y = [normalize(r[0]) for r in rows], [r[1] for r in rows]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
    model = build_pipeline().fit(Xtr, ytr)
    if report:
        print(classification_report(yte, model.predict(Xte), digits=3))
    model = build_pipeline().fit(X, y)  # final model on everything
    ART.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "version": MODEL_VERSION}, ART)
    return model


if __name__ == "__main__":
    train()
    print("saved", ART)
