from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Callable, Iterable, Sequence

import cv2
import numpy as np


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CLASS_BY_TARGET = {
    "drone": 1,
    "fire_extinguisher": 2,
}
BACKGROUND_TOKENS = ("door-camera-live", "face", "resident")
DRONE_TOKENS = ("drone", "uav", "wurenji", "wu-ren-ji")
FIRE_TOKENS = ("fire-hydrant", "fire_hydrant", "hydrant", "fire-extinguisher", "fire_extinguisher", "extinguisher", "xiaofang", "miehuo")
DEFAULT_BBOX = [0.5, 0.5, 0.8, 0.8]
TARGET_NAMES_BY_CLASS = {
    1: {"drone", "uav", "unmanned_aerial_vehicle"},
    2: {"fire_extinguisher", "fire_hydrant", "extinguisher", "hydrant"},
}


def curate_existing_labels(dataset_root: str | Path) -> dict[str, int]:
    dataset = Path(dataset_root)
    summary = {
        "labels_seen": 0,
        "background_labels_cleared": 0,
        "target_labels_rewritten": 0,
        "unchanged": 0,
    }
    for label_path in sorted((dataset / "labels").glob("*/*.txt")):
        summary["labels_seen"] += 1
        name = label_path.name.lower()
        if _is_background_name(name):
            if label_path.read_text(encoding="utf-8").strip():
                summary["background_labels_cleared"] += 1
            label_path.write_text("", encoding="utf-8")
            continue

        class_index = _class_index_from_name(name)
        if class_index is None:
            summary["unchanged"] += 1
            continue

        lines = _rewrite_label_class(label_path, class_index)
        label_path.write_text(lines, encoding="utf-8")
        summary["target_labels_rewritten"] += 1
    return summary


def add_target_named_uploads(
    source_dir: str | Path,
    dataset_root: str | Path,
    max_per_class: int = 40,
    val_ratio: float = 0.2,
    augmentations: Iterable[str] = ("flip", "bright", "dark", "contrast", "blur", "warm", "cool", "gray", "noise"),
    bbox_provider: Callable[[Path], list[float] | list[list[float]] | None] | None = None,
) -> dict[str, object]:
    source = Path(source_dir)
    dataset = Path(dataset_root)
    bbox_provider = bbox_provider or (lambda path: DEFAULT_BBOX)
    existing_stems = _existing_source_stems(dataset)
    per_class = {class_index: 0 for class_index in CLASS_BY_TARGET.values()}
    summary: dict[str, object] = {
        "source_dir": str(source),
        "dataset_root": str(dataset),
        "added_images": 0,
        "added_labels": 0,
        "skipped_existing_source": 0,
        "skipped_non_target": 0,
        "skipped_class_limit": 0,
        "classes": {"drone": 0, "fire_extinguisher": 0},
    }

    for image_path in sorted(_iter_images(source)):
        class_index = _class_index_from_name(image_path.name)
        if class_index is None:
            summary["skipped_non_target"] = int(summary["skipped_non_target"]) + 1
            continue
        target_label = "drone" if class_index == 1 else "fire_extinguisher"
        if per_class[class_index] >= max_per_class:
            summary["skipped_class_limit"] = int(summary["skipped_class_limit"]) + 1
            continue
        if image_path.stem in existing_stems:
            summary["skipped_existing_source"] = int(summary["skipped_existing_source"]) + 1
            continue

        bboxes = _normalize_bboxes(bbox_provider(image_path) or DEFAULT_BBOX)
        split = _split_for_name(image_path.name, val_ratio)
        variants = [("original", None)]
        if split == "train":
            variants.extend((augmentation, augmentation) for augmentation in augmentations)

        image = _read_image(image_path)
        if image is None:
            continue

        for variant_name, augmentation in variants:
            variant_image = _augment_image(image, augmentation)
            variant_bboxes = [_augment_bbox(bbox, augmentation) for bbox in bboxes]
            target_image, target_label_path = _target_paths(dataset, split, image_path, variant_name)
            _write_image(target_image, variant_image)
            target_label_path.write_text(_label_lines(class_index, variant_bboxes), encoding="utf-8")
            summary["added_images"] = int(summary["added_images"]) + 1
            summary["added_labels"] = int(summary["added_labels"]) + 1
            summary["classes"][target_label] = int(summary["classes"][target_label]) + 1
        per_class[class_index] += 1
    return summary


def yolo_bbox_provider(weights_path: str | Path, confidence: float = 0.2) -> Callable[[Path], list[list[float]] | None]:
    from ultralytics import YOLO

    model = YOLO(str(weights_path))

    def _provider(image_path: Path) -> list[list[float]] | None:
        class_index = _class_index_from_name(image_path.name)
        try:
            results = model(str(image_path), verbose=False)
        except TypeError:
            results = model(str(image_path))
        matches: list[tuple[float, list[float]]] = []
        for result in results:
            names = getattr(result, "names", getattr(model, "names", {}))
            for box in getattr(result, "boxes", []):
                conf = _scalar_value(getattr(box, "conf", 0.0))
                if conf < confidence:
                    continue
                label = _normalized_model_label(names.get(int(_scalar_value(getattr(box, "cls", 0))), ""))
                if class_index is not None and label not in TARGET_NAMES_BY_CLASS.get(class_index, set()):
                    continue
                bbox = _xywhn(box)
                matches.append((conf, bbox))
        matches.sort(key=lambda item: item[0], reverse=True)
        return [bbox for _, bbox in matches] or None

    return _provider


def _iter_images(root: Path) -> Iterable[Path]:
    if not root.exists():
        return []
    return (path for path in root.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS)


def _is_background_name(name: str) -> bool:
    return any(token in name for token in BACKGROUND_TOKENS)


def _class_index_from_name(name: str) -> int | None:
    lower_name = name.lower()
    if any(token in lower_name for token in DRONE_TOKENS):
        return 1
    if any(token in lower_name for token in FIRE_TOKENS):
        return 2
    return None


def _rewrite_label_class(label_path: Path, class_index: int) -> str:
    lines = []
    for line in label_path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        lines.append(" ".join([str(class_index), *parts[1:5]]) + "\n")
    return "".join(lines)


def _existing_source_stems(dataset: Path) -> set[str]:
    stems: set[str] = set()
    for image_path in (dataset / "images").glob("*/*"):
        stem = image_path.stem
        stem = stem.replace("__bright", "").replace("__dark", "").replace("__flip", "")
        if "-" in stem:
            maybe_source = "-".join(stem.split("-")[:-1])
            stems.add(maybe_source)
        stems.add(stem)
    return stems


def _split_for_name(name: str, val_ratio: float) -> str:
    if val_ratio <= 0:
        return "train"
    digest = int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:8], 16)
    return "val" if (digest % 10_000) / 10_000 < val_ratio else "train"


def _read_image(path: Path):
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _write_image(path: Path, image) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(path.suffix or ".jpg", image)
    if not ok:
        raise ValueError(f"could not encode image: {path}")
    encoded.tofile(str(path))


def _augment(image, bbox: list[float], augmentation: str | None):
    return _augment_image(image, augmentation), _augment_bbox(bbox, augmentation)


def _augment_image(image, augmentation: str | None):
    if augmentation == "flip":
        return cv2.flip(image, 1)
    if augmentation == "bright":
        return cv2.convertScaleAbs(image, alpha=1.08, beta=14)
    if augmentation == "dark":
        return cv2.convertScaleAbs(image, alpha=0.86, beta=-8)
    if augmentation == "contrast":
        return cv2.convertScaleAbs(image, alpha=1.22, beta=-12)
    if augmentation == "blur":
        return cv2.GaussianBlur(image, (5, 5), 0)
    if augmentation == "warm":
        warmed = image.copy()
        warmed[:, :, 2] = np.clip(warmed[:, :, 2].astype(np.int16) + 18, 0, 255).astype(np.uint8)
        warmed[:, :, 0] = np.clip(warmed[:, :, 0].astype(np.int16) - 8, 0, 255).astype(np.uint8)
        return warmed
    if augmentation == "cool":
        cooled = image.copy()
        cooled[:, :, 0] = np.clip(cooled[:, :, 0].astype(np.int16) + 18, 0, 255).astype(np.uint8)
        cooled[:, :, 2] = np.clip(cooled[:, :, 2].astype(np.int16) - 8, 0, 255).astype(np.uint8)
        return cooled
    if augmentation == "gray":
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if augmentation == "noise":
        rows, cols = image.shape[:2]
        pattern = ((np.indices((rows, cols)).sum(axis=0) % 5) - 2).astype(np.int16) * 4
        noisy = np.clip(image.astype(np.int16) + pattern[:, :, None], 0, 255).astype(np.uint8)
        return noisy
    return image


def _augment_bbox(bbox: list[float], augmentation: str | None) -> list[float]:
    if augmentation == "flip":
        return [1.0 - bbox[0], bbox[1], bbox[2], bbox[3]]
    return bbox


def _target_paths(dataset: Path, split: str, source: Path, variant: str) -> tuple[Path, Path]:
    suffix = source.suffix if source.suffix.lower() in IMAGE_EXTENSIONS else ".jpg"
    stem = source.stem if variant == "original" else f"{source.stem}__{variant}"
    image_path = dataset / "images" / split / f"{stem}{suffix}"
    label_path = dataset / "labels" / split / f"{stem}.txt"
    return _avoid_pair_collision(image_path, label_path)


def _avoid_pair_collision(image_path: Path, label_path: Path) -> tuple[Path, Path]:
    image_path.parent.mkdir(parents=True, exist_ok=True)
    label_path.parent.mkdir(parents=True, exist_ok=True)
    if not image_path.exists() and not label_path.exists():
        return image_path, label_path
    for index in range(2, 10_000):
        next_image = image_path.with_name(f"{image_path.stem}-{index}{image_path.suffix}")
        next_label = label_path.with_name(f"{label_path.stem}-{index}{label_path.suffix}")
        if not next_image.exists() and not next_label.exists():
            return next_image, next_label
    raise RuntimeError(f"too many filename collisions for {image_path.name}")


def _label_line(class_index: int, bbox: list[float]) -> str:
    x, y, w, h = (min(1.0, max(0.0, float(value))) for value in bbox[:4])
    return f"{class_index} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n"


def _label_lines(class_index: int, bboxes: Sequence[list[float]]) -> str:
    return "".join(_label_line(class_index, bbox) for bbox in bboxes)


def _normalize_bboxes(value: list[float] | list[list[float]]) -> list[list[float]]:
    if not value:
        return [DEFAULT_BBOX]
    first = value[0]
    if isinstance(first, (list, tuple)):
        return [[float(item) for item in bbox[:4]] for bbox in value if len(bbox) >= 4]
    return [[float(item) for item in value[:4]]]


def _normalized_model_label(label: object) -> str:
    return str(label).strip().lower().replace(" ", "_").replace("-", "_")


def _scalar_value(value) -> float:
    if isinstance(value, (list, tuple)):
        return _scalar_value(value[0])
    if hasattr(value, "item"):
        return float(value.item())
    return float(value)


def _xywhn(box) -> list[float]:
    value = getattr(box, "xywhn")
    if hasattr(value, "tolist"):
        value = value.tolist()
    while isinstance(value, (list, tuple)) and len(value) == 1 and isinstance(value[0], (list, tuple)):
        value = value[0]
    return [float(item) for item in value[:4]]


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean smart-home object labels and add target-named upload samples.")
    parser.add_argument("--source", default="backend/uploads")
    parser.add_argument("--dataset-root", default="yolo/datasets/smart-home-objects")
    parser.add_argument("--weights", default="yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt")
    parser.add_argument("--max-per-class", type=int, default=40)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument(
        "--augmentations",
        default="flip,bright,dark,contrast,blur,warm,cool,gray,noise",
        help="Comma-separated train split augmentations.",
    )
    parser.add_argument("--summary", default="yolo/runs/curate_objects_summary.json")
    args = parser.parse_args()

    dataset = Path(args.dataset_root)
    clean_summary = curate_existing_labels(dataset)
    provider = yolo_bbox_provider(args.weights) if Path(args.weights).exists() else None
    add_summary = add_target_named_uploads(
        source_dir=args.source,
        dataset_root=dataset,
        max_per_class=args.max_per_class,
        val_ratio=args.val_ratio,
        augmentations=tuple(item.strip() for item in args.augmentations.split(",") if item.strip()),
        bbox_provider=provider,
    )
    summary = {"clean": clean_summary, "add": add_summary}
    output = Path(args.summary)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
