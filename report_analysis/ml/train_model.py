import os
import re
import joblib
import pandas as pd

from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.join(BASE_DIR, "training_data.csv")
MODEL_PATH = os.path.join(BASE_DIR, "medical_test_model.pkl")


def preprocess_ml_text(text: str) -> str:
    """Normalize test label text consistently for training and inference."""
    text = str(text or "").lower().strip()
    text = re.sub(r"[^a-z0-9/\-\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def train():
    data = pd.read_csv(DATASET_PATH)
    data = data.dropna(subset=["text", "label"])
    data["text"] = data["text"].apply(preprocess_ml_text)
    data["label"] = data["label"].astype(str).str.strip()
    data = data[data["text"] != ""]

    features = FeatureUnion([
        (
            "char_tfidf",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(2, 5),
                lowercase=True,
                sublinear_tf=True,
            ),
        ),
        (
            "word_tfidf",
            TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 2),
                lowercase=True,
                token_pattern=r"(?u)\b[a-z0-9/\-]+\b",
                sublinear_tf=True,
            ),
        ),
    ])

    model = Pipeline([
        ("features", features),
        (
            "classifier",
            LogisticRegression(
                max_iter=3000,
                C=8.0,
                class_weight="balanced",
            ),
        ),
    ])

    # Evaluate with StratifiedKFold when every class has >= 2 samples
    min_class_count = int(data["label"].value_counts().min())
    if min_class_count >= 2:
        n_splits = min(3, min_class_count)
        cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
        scores = cross_val_score(model, data["text"], data["label"], cv=cv, scoring="accuracy")
        print(f"CV Accuracy ({n_splits}-fold): {scores.mean():.3f} +/- {scores.std():.3f}")

    model.fit(data["text"], data["label"])
    joblib.dump(model, MODEL_PATH)

    print("Medical test ML model trained successfully!")
    print("Training examples:", len(data))
    print("Test categories/classes:", data["label"].nunique())
    print("Saved model:", MODEL_PATH)


if __name__ == "__main__":
    train()
