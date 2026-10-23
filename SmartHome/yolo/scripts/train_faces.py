from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def build_face_artifacts(raw_dir: Path, manifest_path: Path, embeddings_path: Path) -> dict[str, object]:
    samples = []
    grouped_embeddings: dict[str, list[list[float]]] = {}
    for image_path in sorted(raw_dir.rglob("*")):
        if image_path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        token = image_path.parent.name if image_path.parent != raw_dir else image_path.stem
        embedding = extract_face_embedding(image_path)
        grouped_embeddings.setdefault(token, []).append(embedding)
        samples.append(
            {
                "face_token": token,
                "image": image_path.as_posix(),
                "sha1": hashlib.sha1(image_path.read_bytes()).hexdigest(),
            }
        )

    payload = {
        "pipeline": "yolo_face_crop_plus_embedding",
        "raw_dir": raw_dir.as_posix(),
        "sample_count": len(samples),
        "samples": samples,
        "embedding_model_path": embeddings_path.as_posix(),
    }
    model_payload = {
        "pipeline": "yolo_face_crop_plus_embedding",
        "embedding_version": 1,
        "threshold": 0.9,
        "faces": [
            {
                "face_token": token,
                "sample_count": len(embeddings),
                "embedding": _centroid(embeddings),
            }
            for token, embeddings in sorted(grouped_embeddings.items())
        ],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    embeddings_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    embeddings_path.write_text(json.dumps(model_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def build_face_manifest(raw_dir: Path, output_path: Path) -> dict[str, object]:
    return build_face_artifacts(raw_dir, output_path, output_path.with_name("embeddings.json"))


def extract_face_embedding(image_path: Path, dimensions: int = 64) -> list[float]:
    cv_embedding = _extract_with_opencv(image_path, dimensions)
    if cv_embedding:
        return cv_embedding
    data = image_path.read_bytes()
    digest = hashlib.sha256(data).digest() + hashlib.sha256(data + b":2").digest()
    values = [(byte / 255) for byte in digest[:dimensions]]
    return _normalize(values)


def _extract_with_opencv(image_path: Path, dimensions: int) -> list[float] | None:
    try:
        import cv2
    except ImportError:
        return None

    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None

    crop = image
    try:
        cascade = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"))
        faces = cascade.detectMultiScale(image, scaleFactor=1.1, minNeighbors=4)
        if len(faces):
            x, y, width, height = max(faces, key=lambda item: item[2] * item[3])
            crop = image[y : y + height, x : x + width]
    except Exception:
        pass

    side = max(8, int(math.sqrt(dimensions)))
    resized = cv2.resize(crop, (side, side), interpolation=cv2.INTER_AREA)
    values = [float(value) / 255 for value in resized.flatten()[:dimensions]]
    return _normalize(values)


def _centroid(embeddings: list[list[float]]) -> list[float]:
    if not embeddings:
        return []
    length = len(embeddings[0])
    averaged = [sum(embedding[index] for embedding in embeddings) / len(embeddings) for index in range(length)]
    return _normalize(averaged)


def _normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [round(value / norm, 6) for value in values]


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare face enrollment samples for the smart-home access pipeline.")
    parser.add_argument("--raw-dir", default="yolo/datasets/faces/raw")
    parser.add_argument("--output", default="yolo/runs/faces/face_manifest.json")
    parser.add_argument("--embeddings-output", default="yolo/runs/faces/embeddings.json")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    if not raw_dir.exists():
        raise SystemExit(f"Face raw dataset directory not found: {raw_dir}")

    payload = build_face_artifacts(raw_dir, Path(args.output), Path(args.embeddings_output))
    print(f"Wrote {payload['sample_count']} face samples to {args.output}")
    print(f"Wrote face embedding model to {args.embeddings_output}")


if __name__ == "__main__":
    main()
