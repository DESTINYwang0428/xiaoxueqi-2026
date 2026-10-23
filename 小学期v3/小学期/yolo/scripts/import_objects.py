from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import zipfile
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
    "extinguisher": "fire_extinguisher",
    "light_bulb": "light_bulb",
    "light-bulb": "light_bulb",
    "light bulb": "light_bulb",
    "bulb": "light_bulb",
    "lamp": "light_bulb",
}


def import_yolo_export(source: Path, target: Path) -> dict[str, Any]:
    if source.suffix.lower() == ".zip":
        with tempfile.TemporaryDirectory() as temp_dir:
            with zipfile.ZipFile(source) as archive:
                archive.extractall(temp_dir)
            return _import_from_directory(_find_dataset_root(Path(temp_dir)), target)
    return _import_from_directory(_find_dataset_root(source), target)


def _import_from_directory(source: Path, target: Path) -> dict[str, Any]:
    class_mapping = _class_mapping(source / "data.yaml")
    imported_images = 0
    imported_labels = 0
    skipped_labels: list[str] = []

    for split in ("train", "val"):
        source_image_dir = source / "images" / split
        source_label_dir = source / "labels" / split
        target_image_dir = target / "images" / split
        target_label_dir = target / "labels" / split
        target_image_dir.mkdir(parents=True, exist_ok=True)
        target_label_dir.mkdir(parents=True, exist_ok=True)

        if source_image_dir.exists():
            for image_path in sorted(source_image_dir.iterdir()):
                if image_path.is_file() and image_path.suffix.lower() in IMAGE_EXTENSIONS:
                    destination = _avoid_collision(target_image_dir / image_path.name)
                    shutil.copyfile(image_path, destination)
                    imported_images += 1

        if source_label_dir.exists():
            for label_path in sorted(source_label_dir.glob("*.txt")):
                remapped, skipped = _remap_label_file(label_path, class_mapping)
                skipped_labels.extend(f"{label_path.name}:{line}" for line in skipped)
                destination = target_label_dir / label_path.name
                destination = _avoid_collision(destination)
                destination.write_text(remapped, encoding="utf-8")
                imported_labels += 1

    return {
        "source": str(source),
        "target": str(target),
        "imported_images": imported_images,
        "imported_labels": imported_labels,
        "class_mapping": {str(source_index): target_index for source_index, target_index in class_mapping.items()},
        "skipped_labels": skipped_labels,
    }


def _class_mapping(data_yaml: Path) -> dict[int, int]:
    if not data_yaml.exists():
        raise SystemExit(f"YOLO export missing data.yaml: {data_yaml}")

    names = _parse_names(data_yaml)
    mapping: dict[int, int] = {}
    for source_index, name in names.items():
        normalized = _normalize_label(name)
        target_label = ALIASES.get(normalized)
        if target_label is not None:
            mapping[source_index] = TARGET_CLASS_INDEX[target_label]
    if not mapping:
        raise SystemExit(f"No supported labels found in {data_yaml}")
    return mapping


def _parse_names(data_yaml: Path) -> dict[int, str]:
    lines = data_yaml.read_text(encoding="utf-8").splitlines()
    names: dict[int, str] = {}
    in_names = False
    for line in lines:
        stripped = line.strip().lstrip("\ufeff")
        if stripped.startswith("names:"):
            in_names = True
            remainder = stripped.split(":", 1)[1].strip()
            if remainder.startswith("[") and remainder.endswith("]"):
                for index, name in enumerate(item.strip().strip("'\"") for item in remainder.strip("[]").split(",")):
                    if name:
                        names[index] = name
            continue
        if in_names:
            if not stripped or ":" not in stripped:
                continue
            key, value = stripped.split(":", 1)
            if key.strip().isdigit():
                names[int(key.strip())] = value.strip().strip("'\"")
    return names


def _remap_label_file(label_path: Path, class_mapping: dict[int, int]) -> tuple[str, list[str]]:
    output_lines: list[str] = []
    skipped: list[str] = []
    for line_number, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.strip().lstrip("\ufeff").split()
        try:
            source_index = int(parts[0])
        except (IndexError, ValueError):
            skipped.append(f"{line_number}:bad_class")
            continue
        target_index = class_mapping.get(source_index)
        if target_index is None:
            skipped.append(f"{line_number}:unsupported_class_{source_index}")
            continue
        output_lines.append(" ".join([str(target_index), *parts[1:]]))
    return "\n".join(output_lines) + ("\n" if output_lines else ""), skipped


def _find_dataset_root(source: Path) -> Path:
    if (source / "data.yaml").exists():
        return source
    candidates = sorted(path for path in source.rglob("data.yaml") if path.is_file())
    if not candidates:
        raise SystemExit(f"Could not find data.yaml under {source}")
    return candidates[0].parent


def _normalize_label(label: str) -> str:
    return label.strip().lower().replace("-", "_").replace(" ", "_")


def _avoid_collision(path: Path) -> Path:
    if not path.exists():
        return path
    counter = 2
    while True:
        candidate = path.with_name(f"{path.stem}-{counter}{path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Import external YOLO exports into the smart-home object dataset.")
    parser.add_argument("--source", required=True, help="External YOLO export folder or zip.")
    parser.add_argument("--target", default="yolo/datasets/smart-home-objects")
    parser.add_argument("--summary", default="")
    args = parser.parse_args()

    summary = import_yolo_export(Path(args.source), Path(args.target))
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    if args.summary:
        summary_path = Path(args.summary)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
