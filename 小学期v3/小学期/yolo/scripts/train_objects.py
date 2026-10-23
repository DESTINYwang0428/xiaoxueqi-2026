from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.append(str(SCRIPT_DIR))

from validate_objects import validate_object_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the smart-home YOLO object detector.")
    parser.add_argument("--data", default="yolo/data/smart_home.yaml", help="YOLO dataset yaml path.")
    parser.add_argument("--model", default="yolov8n.pt", help="Base YOLO weights.")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--project", default="yolo/runs")
    parser.add_argument("--name", default="smart-home-objects")
    args = parser.parse_args()

    data_path = Path(args.data)
    if not data_path.exists():
        raise SystemExit(f"Dataset yaml not found: {data_path}")

    ensure_dataset_ready(data_path)

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("Install ultralytics first: pip install ultralytics") from exc

    project_path = Path(args.project)
    if not project_path.is_absolute():
        project_path = Path.cwd() / project_path

    model = YOLO(args.model)
    model.train(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        project=str(project_path),
        name=args.name,
    )


def ensure_dataset_ready(data_path: Path) -> dict[str, object]:
    dataset_root = _dataset_root_from_yaml(data_path)
    report = validate_object_dataset(dataset_root)
    if not report["ready_for_training"]:
        missing = ", ".join(report["missing_required_coverage"]) or "unknown coverage"
        invalid = []
        for split, split_report in report["splits"].items():
            invalid.extend(f"{split}:{item}" for item in split_report["invalid_labels"])
            invalid.extend(f"{split}:missing_label:{item}" for item in split_report["missing_labels"])
        invalid_text = f"; invalid/missing labels: {', '.join(invalid)}" if invalid else ""
        raise SystemExit(f"Object dataset is not ready for training; missing required coverage: {missing}{invalid_text}")
    return report


def _dataset_root_from_yaml(data_path: Path) -> Path:
    dataset_path = None
    for line in data_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("path:"):
            dataset_path = stripped.split(":", 1)[1].strip().strip("'\"")
            break
    if not dataset_path:
        raise SystemExit(f"Dataset yaml missing path: {data_path}")
    root = Path(dataset_path)
    if not root.is_absolute():
        yaml_relative = data_path.parent / root
        cwd_relative = Path.cwd() / root
        root = yaml_relative if yaml_relative.exists() else cwd_relative
    return root


if __name__ == "__main__":
    main()
