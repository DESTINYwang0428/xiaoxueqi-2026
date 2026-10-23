from __future__ import annotations

import json
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

from .recognition import YOLO_OBJECT_LABELS, resolve_object_weights_path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
REQUIRED_OBJECT_LABELS = ["drone", "fire_extinguisher"]
YOLO_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "yolo" / "scripts"
if YOLO_SCRIPTS_DIR.exists() and str(YOLO_SCRIPTS_DIR) not in sys.path:
    sys.path.append(str(YOLO_SCRIPTS_DIR))
try:
    from validate_objects import validate_object_dataset
except ImportError:
    validate_object_dataset = None
try:
    from train_faces import build_face_artifacts
except ImportError:
    build_face_artifacts = None


class YoloWorkspace:
    """Filesystem contract between the app, collected samples, and YOLO training."""

    def __init__(self, root: str | Path = "yolo"):
        self.root = Path(root)
        self.object_dataset = self.root / "datasets" / "smart-home-objects"
        self.face_raw_dataset = self.root / "datasets" / "faces" / "raw"
        self.face_manifest = self.root / "runs" / "faces" / "face_manifest.json"
        self.face_embeddings = self.root / "runs" / "faces" / "embeddings.json"
        self.object_weights = resolve_object_weights_path(self.root)
        self._ensure_directories()

    def save_face_sample(self, face_token: str, source_image_path: str | Path) -> str:
        token = _safe_token(face_token)
        member_dir = self.face_raw_dataset / token
        member_dir.mkdir(parents=True, exist_ok=True)

        source = Path(source_image_path)
        suffix = source.suffix if source.suffix else ".jpg"
        target = member_dir / f"{uuid.uuid4().hex}{suffix}"
        shutil.copyfile(source, target)
        return str(target)

    def refresh_face_embeddings(self) -> bool:
        if build_face_artifacts is None:
            return False
        if not self.face_raw_dataset.exists():
            return False
        build_face_artifacts(self.face_raw_dataset, self.face_manifest, self.face_embeddings)
        if not self.face_embeddings.exists():
            return False
        try:
            payload = json.loads(self.face_embeddings.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        faces = payload.get("faces")
        return isinstance(faces, list) and bool(faces)

    def save_object_sample(
        self,
        label: str,
        split: str,
        source_image_path: str | Path,
        original_filename: str,
        yolo_label: str | None = None,
    ) -> dict[str, Any]:
        if label not in YOLO_OBJECT_LABELS:
            raise ValueError(f"unsupported object label: {label}")
        if split not in {"train", "val"}:
            raise ValueError(f"unsupported dataset split: {split}")

        image_name = _safe_filename(original_filename)
        image_target = self.object_dataset / "images" / split / image_name
        image_target = _avoid_collision(image_target)
        shutil.copyfile(source_image_path, image_target)

        label_target = None
        if yolo_label is not None and yolo_label.strip():
            label_target = self.object_dataset / "labels" / split / f"{image_target.stem}.txt"
            label_target.write_text(yolo_label.strip() + "\n", encoding="utf-8")

        return {
            "label": label,
            "class_index": YOLO_OBJECT_LABELS.index(label),
            "split": split,
            "image_path": str(image_target),
            "label_path": str(label_target) if label_target else None,
            "needs_annotation": label_target is None,
        }

    def status(self) -> dict[str, Any]:
        train_counts = self._object_split_counts("train")
        val_counts = self._object_split_counts("val")
        coverage = self._object_coverage()
        face_samples = self._face_sample_counts()
        return {
            "root": str(self.root),
            "object_detection": {
                "labels": YOLO_OBJECT_LABELS,
                "dataset": {
                    "path": str(self.object_dataset),
                    "train": {**train_counts, **coverage["splits"]["train"]},
                    "val": {**val_counts, **coverage["splits"]["val"]},
                    "required_labels": REQUIRED_OBJECT_LABELS,
                    "missing_required_coverage": coverage["missing_required_coverage"],
                    "ready_for_training": coverage["ready_for_training"],
                },
                "weights": {
                    "path": str(self.object_weights),
                    "exists": self.object_weights.exists(),
                },
                "ready_for_real_inference": self.object_weights.exists(),
                "train_command": (
                    "python yolo/scripts/train_objects.py "
                    "--data yolo/data/smart_home.yaml --model yolov8n.pt --epochs 80"
                ),
            },
            "face_recognition": {
                "raw_dataset": str(self.face_raw_dataset),
                "raw_samples": face_samples,
                "manifest_path": str(self.face_manifest),
                "manifest_exists": self.face_manifest.exists(),
                "embedding_model_path": str(self.face_embeddings),
                "embedding_model_exists": self.face_embeddings.exists(),
                "ready_for_training": any(count > 0 for count in face_samples.values()),
                "ready_for_image_identification": self.face_embeddings.exists(),
                "train_command": (
                    "python yolo/scripts/train_faces.py --raw-dir yolo/datasets/faces/raw "
                    "--output yolo/runs/faces/face_manifest.json "
                    "--embeddings-output yolo/runs/faces/embeddings.json"
                ),
            },
            "arduino": {
                "image_upload_endpoint": "/api/hardware/image",
                "command_pull_endpoint": "/api/hardware/commands?device_id=arduino-uno-01",
                "ack_endpoint": "/api/hardware/ack",
            },
        }

    def dataset_sources(self) -> list[dict[str, Any]]:
        manifest = self.root / "data" / "dataset_sources.json"
        if not manifest.exists():
            manifest = Path("yolo") / "data" / "dataset_sources.json"
        if not manifest.exists():
            return []
        data = json.loads(manifest.read_text(encoding="utf-8"))
        return list(data.get("sources", []))

    def _ensure_directories(self) -> None:
        for split in ("train", "val"):
            (self.object_dataset / "images" / split).mkdir(parents=True, exist_ok=True)
            (self.object_dataset / "labels" / split).mkdir(parents=True, exist_ok=True)
        self.face_raw_dataset.mkdir(parents=True, exist_ok=True)
        (self.root / "runs" / "faces").mkdir(parents=True, exist_ok=True)

    def _object_split_counts(self, split: str) -> dict[str, int]:
        images = self.object_dataset / "images" / split
        labels = self.object_dataset / "labels" / split
        return {
            "images": _count_files(images, IMAGE_EXTENSIONS),
            "labels": _count_files(labels, {".txt"}),
        }

    def _object_coverage(self) -> dict[str, Any]:
        if validate_object_dataset is not None:
            report = validate_object_dataset(self.object_dataset)
            return {
                "splits": report["splits"],
                "missing_required_coverage": report["missing_required_coverage"],
                "ready_for_training": report["ready_for_training"],
            }

        split_reports = {split: self._object_split_report(split) for split in ("train", "val")}
        missing_required = []
        for split, report in split_reports.items():
            for label in REQUIRED_OBJECT_LABELS:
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
            "splits": split_reports,
            "missing_required_coverage": missing_required,
            "ready_for_training": ready,
        }

    def _object_split_report(self, split: str) -> dict[str, Any]:
        image_dir = self.object_dataset / "images" / split
        label_dir = self.object_dataset / "labels" / split
        image_paths = sorted(path for path in image_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS) if image_dir.exists() else []
        label_paths = sorted(path for path in label_dir.iterdir() if path.is_file() and path.suffix.lower() == ".txt") if label_dir.exists() else []
        image_stems = {path.stem for path in image_paths}
        label_stems = {path.stem for path in label_paths}
        annotations = {name: 0 for name in YOLO_OBJECT_LABELS}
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
                if class_index < 0 or class_index >= len(YOLO_OBJECT_LABELS):
                    invalid_labels.append(f"{label_path.name}:{line_number}:unknown_class_{class_index}")
                    continue
                if any(value < 0 or value > 1 for value in coords):
                    invalid_labels.append(f"{label_path.name}:{line_number}:box_out_of_range")
                    continue
                annotations[YOLO_OBJECT_LABELS[class_index]] += 1

        return {
            "annotations": annotations,
            "missing_labels": sorted(f"{stem}.txt" for stem in image_stems - label_stems),
            "orphan_labels": sorted(f"{stem}.txt" for stem in label_stems - image_stems),
            "invalid_labels": invalid_labels,
        }

    def _face_sample_counts(self) -> dict[str, int]:
        if not self.face_raw_dataset.exists():
            return {}
        return {
            path.name: _count_files(path, IMAGE_EXTENSIONS)
            for path in sorted(self.face_raw_dataset.iterdir())
            if path.is_dir()
        }


def _count_files(path: Path, extensions: set[str]) -> int:
    if not path.exists():
        return 0
    return sum(1 for item in path.iterdir() if item.is_file() and item.suffix.lower() in extensions)


def _has_paired_samples(counts: dict[str, int]) -> bool:
    return counts["images"] > 0 and counts["labels"] > 0


def _safe_token(token: str) -> str:
    cleaned = "".join(char for char in token.strip().lower() if char.isalnum() or char in ("-", "_"))
    return cleaned or f"face-{uuid.uuid4().hex[:8]}"


def _safe_filename(filename: str) -> str:
    candidate = Path(filename or "sample.jpg").name
    stem = "".join(char for char in Path(candidate).stem if char.isalnum() or char in ("-", "_"))
    suffix = Path(candidate).suffix.lower() or ".jpg"
    return f"{stem or 'sample'}{suffix}"


def _avoid_collision(path: Path) -> Path:
    if not path.exists():
        return path
    return path.with_name(f"{path.stem}-{uuid.uuid4().hex[:8]}{path.suffix}")
