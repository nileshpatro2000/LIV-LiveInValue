import argparse
import sys
from pathlib import Path

from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from training.train_classifier import DEFAULT_DATASET, build_pipeline, load_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the complaint classifier on a fixed holdout split.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--test-size", type=float, default=0.25)
    parser.add_argument("--random-state", type=int, default=42)
    args = parser.parse_args()
    if not 0 < args.test_size < 1:
        parser.error("--test-size must be between 0 and 1")

    texts, labels = load_dataset(args.dataset)
    train_texts, test_texts, train_labels, test_labels = train_test_split(
        texts,
        labels,
        test_size=args.test_size,
        random_state=args.random_state,
        stratify=labels,
    )
    pipeline = build_pipeline()
    pipeline.fit(train_texts, train_labels)
    predictions = pipeline.predict(test_texts)
    print(f"Examples: {len(texts)} total; {len(train_texts)} train; {len(test_texts)} test")
    print(f"Accuracy: {accuracy_score(test_labels, predictions):.4f}")
    print(
        classification_report(
            test_labels,
            predictions,
            labels=sorted(set(labels)),
            zero_division=0,
            digits=4,
        )
    )


if __name__ == "__main__":
    main()
