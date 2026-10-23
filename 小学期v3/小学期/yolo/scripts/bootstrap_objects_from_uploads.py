from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
TARGET_CLASS_INDEX = {
    "person": 0,
    "drone": 1,
    "fire_extinguisher": 2,
    "light_bulb": 3,
}
ALIASES = {
    "person": "person",
    "people": "person",
    "human": "person",
    "drone": "drone",
    "uav": "drone",
    "unmanned_aerial_vehicle": "drone",
    "fire_extinguisher": "fire_extinguisher",
    "fire-extinguisher": "fire_extinguisher",
    "fire extinguisher": "fire_extinguisher",
    "fireextinguisher": "fire_extinguisher",
    "extinguisher": "fire_extinguisher",
    "miehuoqi": "fire_extinguisher",
    "灭火器": "fire_extinguisher",
    "light_bulb": "light_bulb",
    "light-bulb": "light_bulb",
    "light bulb": "light_bulb",
    "bulb": "light_bulb",
    "lamp": "light_bulb",
}
DEFAULT_MIN_CONFIDENCE = {
    "drone": 0.85,
    "fire_extinguisher": 0.78,
}


def bootstrap_from_uploads(
    source_dir: str | Path = "backend/uploads",
    target_dir: str | Path = "yolo/datasets/smart-home-objects",
    weights_path: str | Path = "yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt",
    min_confidence: dict[str, float] | None = None,
    val_ratio: float = 0.2,
    augmentations: tuple[str, ...] = ("flip", "bright", "dark"),
    max_per_class: int = 0,
) -> dict[str, Any]:
    source_root = Path(source_dir)
    target_root = Path(target_dir)
    thresholds = {**DEFAULT_MIN_CONFIDENCE, **(min_confidence or {})}
    candidates = _collect_candidates(source_root, Path(weights_path), thresholds, max_per_class)
    assignments = _assign_splits(candidates, val_ratio)

    _ensure_dataset_dirs(target_root)
    summary = {
        "source_dir": str(source_root),
        "target_dir": str(target_root),
        "weights_path": str(weights_path),
        "min_confidence": thresholds,
        "accepted_images": 0,
        "written_images": 0,
        "annotations": {label: 0 for label in TARGET_CLASS_INDEX},
        "skipped": {
            "unreadable_images": 0,
            "no_high_confidence_detection": 0,
        },
    }

    for candidate in assignments:
        image = _read_image(candidate["path"])
        if image is None:
            summary["skipped"]["unreadable_images"] += 1
            continue

        summary["accepted_images"] += 1
        variants = [("original", image, candidate["labels"])]
        if candidate["split"] == "train":
            variants.extend(_augment_variants(image, candidate["labels"], augmentations))

        for suffix, variant_image, labels in variants:
            image_path, label_path = _target_paths(target_root, candidate["split"], candidate["path"], suffix)
            _write_image(image_path, variant_image)
            label_path.write_text(_label_lines(labels), encoding="utf-8")
            summary["written_images"] += 1
            for item in labels:
                summary["annotations"][item["label"]] += 1

    summary["skipped"]["no_high_confidence_detection"] = max(0, _count_images(source_root) - len(candidates))
    return summary


def _collect_candidates(
    source_root: Path,
    weights_path: Path,
    min_confidence: dict[str, float],
    max_per_class: int,
) -> list[dict[str, Any]]:
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("Install ultralytics first: pip install ultralytics") from exc

    model = YOLO(str(weights_path))
    candidates: list[dict[str, Any]] = []
    accepted_per_class = {label: 0 for label in TARGET_CLASS_INDEX}
    for image_path in sorted(_iter_images(source_root)):
        labels = _predict_labels(model, image_path, min_confidence)
        if not labels:
            continue
        primary_label = labels[0]["label"]
        if max_per_class and accepted_per_class[primary_label] >= max_per_class:
            continue
        accepted_per_class[primary_label] += 1
        candidates.append({"path": image_path, "labels": labels, "primary_label": primary_label})
    return candidates


def _predict_labels(model: Any, image_path: Path, min_confidence: dict[str, float]) -> list[dict[str, Any]]:
    try:
        results = model(str(image_path), verbose=False)
    except TypeError:
        results = model(str(image_path))

    labels: list[dict[str, Any]] = []
    for result in results:
        names = getattr(result, "names", getattr(model, "names", {}))
        for box in getattr(result, "boxes", []):
            cls_index = int(_scalar_value(getattr(box, "cls", 0)))
            label = _normalize_label(str(names.get(cls_index, cls_index)))
            if label not in TARGET_CLASS_INDEX:
                continue
            confidence = float(_scalar_value(getattr(box, "conf", 0.0)))
            if confidence < min_confidence.get(label, 1.0):
                continue
            labels.append({"label": label, "confidence": confidence, "xywhn": _xywhn(box)})
    return labels


def _assign_splits(candidates: list[dict[str, Any]], val_ratio: float) -> list[dict[str, Any]]:
    by_label: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        by_label.setdefault(candidate["primary_label"], []).append(candidate)

    assigned: list[dict[str, Any]] = []
    for label_candidates in by_label.values():
        ordered = sorted(label_candidates, key=lambda item: item["path"].name)
        val_count = 0 if val_ratio <= 0 or len(ordered) < 2 else max(1, round(len(ordered) * val_ratio))
        val_names = {item["path"].name for item in ordered[:val_count]}
        for item in ordered:
            assigned_item = {**item, "split": "val" if item["path"].name in val_names else "train"}
            assigned.append(assigned_item)
    return sorted(assigned, key=lambda item: item["path"].name)


def _augment_variants(image: Any, labels: list[dict[str, Any]], augmentations: tuple[str, ...]) -> list[tuple[str, Any, list[dict[str, Any]]]]:
    import cv2

    variants: list[tuple[str, Any, list[dict[str, Any]]]] = []
    if "flip" in augmentations:
        flipped_image = cv2.flip(image, 1)
        flipped_labels = [{**item, "xywhn": [1.0 - item["xywhn"][0], *item["xywhn"][1:]]} for item in labels]
        variants.append(("flip", flipped_image, flipped_labels))
    if "bright" in augmentations:
        variants.append(("bright", cv2.convertScaleAbs(image, alpha=1.08, beta=18), labels))
    if "dark" in augmentations:
        variants.append(("dark", cv2.convertScaleAbs(image, alpha=0.9, beta=-12), labels))
    return variants


def _read_image(image_path: Path) -> Any | None:
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise SystemExit("Install opencv-python and numpy first.") from exc

    try:
        data = np.frombuffer(image_path.read_bytes(), dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _write_image(image_path: Path, image: Any) -> None:
    import cv2

    image_path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(image_path.suffix or ".jpg", image)
    if not ok:
        raise RuntimeError(f"Failed to encode image: {image_path}")
    image_path.write_bytes(encoded.tobytes())


def _target_paths(target_root: Path, split: str, source_path: Path, suffix: str) -> tuple[Path, Path]:
    safe_stem = _safe_stem(source_path.stem)
    if suffix != "original":
        safe_stem = f"{safe_stem}__{suffix}"
    elif suffix == "original":
        safe_stem = f"{safe_stem}-{hashlib.sha1(str(source_path).encode('utf-8')).hexdigest()[:8]}"
    image_dir = target_root / "images" / split
    label_dir = target_root / "labels" / split
    final_stem = _avoid_pair_collision(image_dir, label_dir, safe_stem)
    return image_dir / f"{final_stem}.jpg", label_dir / f"{final_stem}.txt"


def _label_lines(labels: list[dict[str, Any]]) -> str:
    lines = []
    for item in labels:
        class_index = TARGET_CLASS_INDEX[item["label"]]
        x, y, width, height = [max(0.0, min(1.0, float(value))) for value in item["xywhn"]]
        lines.append(f"{class_index} {x:.6f} {y:.6f} {width:.6f} {height:.6f}")
    return "\n".join(lines) + "\n"


def _xywhn(box: Any) -> list[float]:
    xywhn = getattr(box, "xywhn", None)
    if xywhn is None:
        raise ValueError("YOLO box missing xywhn coordinates")
    values = xywhn[0] if isinstance(xywhn, (list, tuple)) else xywhn
    if hasattr(values, "tolist"):
        values = values.tolist()
    if isinstance(values, list) and len(values) == 1 and isinstance(values[0], list):
        values = values[0]
    return [float(_scalar_value(value)) for value in values[:4]]


def _scalar_value(value: Any) -> float:
    if isinstance(value, (list, tuple)):
        return _scalar_value(value[0])
    if hasattr(value, "item"):
        return float(value.item())
    return float(value)


def _normalize_label(label: str) -> str:
    normalized = label.strip().lower().replace("-", "_").replace(" ", "_")
    return ALIASES.get(normalized, normalized)


def _iter_images(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return [path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS]


def _count_images(root: Path) -> int:
    return len(_iter_images(root))


def _ensure_dataset_dirs(target_root: Path) -> None:
    for split in ("train", "val"):
        (target_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (target_root / "labels" / split).mkdir(parents=True, exist_ok=True)


def _safe_stem(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in {"-", "_"} else "-" for char in value)
    return safe.strip("-")[:96] or "sample"


def _avoid_pair_collision(image_dir: Path, label_dir: Path, stem: str) -> str:
    if not (image_dir / f"{stem}.jpg").exists() and not (label_dir / f"{stem}.txt").exists():
        return stem
    counter = 2
    while True:
        candidate = f"{stem}-{counter}"
        if not (image_dir / f"{candidate}.jpg").exists() and not (label_dir / f"{candidate}.txt").exists():
            return candidate
        counter += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap YOLO object samples from uploaded camera images.")
    parser.add_argument("--source", default="backend/uploads")
    parser.add_argument("--target", default="yolo/datasets/smart-home-objects")
    parser.add_argument("--weights", default="yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt")
    parser.add_argument("--drone-conf", type=float, default=0.85)
    parser.add_argument("--fire-conf", type=float, default=0.78)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--max-per-class", type=int, default=0)
    parser.add_argument("--augmentations", default="flip,bright,dark")
    parser.add_argument("--summary", default="yolo/runs/bootstrap_objects_summary.json")
    args = parser.parse_args()

    augmentations = tuple(item.strip() for item in args.augmentations.split(",") if item.strip())
    summary = bootstrap_from_uploads(
        source_dir=args.source,
        target_dir=args.target,
        weights_path=args.weights,
        min_confidence={"drone": args.drone_conf, "fire_extinguisher": args.fire_conf},
        val_ratio=args.val_ratio,
        augmentations=augmentations,
        max_per_class=args.max_per_class,
    )
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    summary_path = Path(args.summary)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
