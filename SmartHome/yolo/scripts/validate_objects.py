from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CLASS_NAMES = ["person", "drone", "fire_extinguisher", "light_bulb"]
REQUIRED_LABELS = ["drone", "fire_extinguisher"]


def validate_object_dataset(dataset_root: Path) -> dict[str, Any]:
    split_reports = {split: _validate_split(dataset_root, split) for split in ("train", "val")}
    missing_required = []
    for split, report in split_reports.items():
        for label in REQUIRED_LABELS:
            if report["annotations"].get(label, 0) <= 0:
                missing_required.append(f"{split}:{label}")

    ready = (
        not missing_required
        and not split_reports["train"]["missing_labels"]
        and not split_reports["val"]["missing_labels"]
        and not split_reports["train"]["invalid_labels"]
        and not split_reports["val"]["invalid_labels"]
    )

    return {
        "dataset_root": dataset_root.as_posix(),
        "class_names": CLASS_NAMES,
        "required_labels": REQUIRED_LABELS,
        "splits": split_reports,
        "missing_required_coverage": missing_required,
        "ready_for_training": ready,
    }


def _validate_split(dataset_root: Path, split: str) -> dict[str, Any]:
    image_dir = dataset_root / "images" / split
    label_dir = dataset_root / "labels" / split
    image_paths = sorted(path for path in image_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS) if image_dir.exists() else []
    label_paths = sorted(path for path in label_dir.iterdir() if path.is_file() and path.suffix.lower() == ".txt") if label_dir.exists() else []
    label_stems = {path.stem for path in label_paths}
    image_stems = {path.stem for path in image_paths}
    annotations = {name: 0 for name in CLASS_NAMES}
    invalid_labels = []

    for label_path in label_paths:
        for line_number, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            parts = line.split()
            if len(parts) < 5:
                invalid_labels.append(f"{label_path.name}:{line_number}:too_few_fields")
                continue
            try:
                class_index = int(parts[0])
                coords = [float(value) for value in parts[1:5]]
            except ValueError:
                invalid_labels.append(f"{label_path.name}:{line_number}:not_numeric")
                continue
            if class_index < 0 or class_index >= len(CLASS_NAMES):
                invalid_labels.append(f"{label_path.name}:{line_number}:unknown_class_{class_index}")
                continue
            if any(value < 0 or value > 1 for value in coords):
                invalid_labels.append(f"{label_path.name}:{line_number}:box_out_of_range")
                continue
            annotations[CLASS_NAMES[class_index]] += 1

    return {
        "images": len(image_paths),
        "labels": len(label_paths),
        "annotations": annotations,
        "missing_labels": sorted(f"{stem}.txt" for stem in image_stems - label_stems),
        "orphan_labels": sorted(f"{stem}.txt" for stem in label_stems - image_stems),
        "invalid_labels": invalid_labels,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate smart-home YOLO object dataset coverage before training.")
    parser.add_argument("--dataset-root", default="yolo/datasets/smart-home-objects")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    report = validate_object_dataset(Path(args.dataset_root))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
