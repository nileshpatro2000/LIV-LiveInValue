import argparse
import csv
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

SERVICE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = SERVICE_ROOT / "training" / "data" / "complaint_samples.csv"
DEFAULT_OUTPUT = SERVICE_ROOT / "artifacts" / "classifier.joblib"
MODEL_VERSION = "tfidf-logistic-v1"


def load_dataset(path: Path) -> tuple[list[str], list[str]]:
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows or any(not row.get("text") or not row.get("label") for row in rows):
        raise ValueError(f"Dataset {path} is empty or contains an incomplete row")
    return [row["text"].strip() for row in rows], [row["label"].strip() for row in rows]


def build_pipeline() -> Pipeline:
    return Pipeline(
        [
            (
                "features",
                FeatureUnion(
                    [
                        (
                            "word_tfidf",
                            TfidfVectorizer(
                                lowercase=True,
                                strip_accents="unicode",
                                ngram_range=(1, 2),
                                sublinear_tf=True,
                            ),
                        ),
                        (
                            "char_tfidf",
                            TfidfVectorizer(
                                lowercase=True,
                                strip_accents="unicode",
                                analyzer="char_wb",
                                ngram_range=(3, 5),
                                sublinear_tf=True,
                            ),
                        ),
                    ]
                ),
            ),
            (
                "classifier",
                LogisticRegression(
                    max_iter=2000,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the complaint category classifier.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    texts, labels = load_dataset(args.dataset)
    pipeline = build_pipeline()
    pipeline.fit(texts, labels)
    artifact = {
        "model_version": MODEL_VERSION,
        "pipeline": pipeline,
        "labels": sorted(set(labels)),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, args.output)
    print(f"Trained {MODEL_VERSION} from {len(texts)} examples across {len(set(labels))} categories.")
    print(f"Artifact written to {args.output.resolve()}")


if __name__ == "__main__":
    main()
