from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
RECOMMENDED_SAMPLES_PER_USER = 5


def build_face_artifacts(raw_dir: Path, manifest_path: Path, embeddings_path: Path) -> dict[str, object]:
    runtime = _load_arcface_runtime()
    pipeline = "insightface_arcface" if runtime else "yolo_face_crop_plus_embedding"
    samples = []
    skipped_samples = []
    grouped_embeddings: dict[str, list[list[float]]] = {}
    for image_path in sorted(raw_dir.rglob("*")):
        if image_path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        token = image_path.parent.name if image_path.parent != raw_dir else image_path.stem
        embedding = extract_face_embedding(image_path, runtime)
        if embedding is None:
            skipped_samples.append(
                {
                    "face_token": token,
                    "image": image_path.as_posix(),
                    "reason": "no_face_detected",
                }
            )
            continue
        grouped_embeddings.setdefault(token, []).append(embedding)
        samples.append(
            {
                "face_token": token,
                "image": image_path.as_posix(),
                "sha1": hashlib.sha1(image_path.read_bytes()).hexdigest(),
            }
        )

    payload = {
        "pipeline": pipeline,
        "raw_dir": raw_dir.as_posix(),
        "dataset_layout": "users/<face_token>/*.jpg, recommended 5 photos per user",
        "recommended_samples_per_user": RECOMMENDED_SAMPLES_PER_USER,
        "sample_count": len(samples),
        "skipped_count": len(skipped_samples),
        "samples": samples,
        "skipped_samples": skipped_samples,
        "embedding_model_path": embeddings_path.as_posix(),
    }
    model_payload = {
        "pipeline": pipeline,
        "embedding_version": 1,
        "threshold": 0.72,
        "match_margin": 0.08,
        "recommended_samples_per_user": RECOMMENDED_SAMPLES_PER_USER,
        "faces": [
            {
                "face_token": token,
                "sample_count": len(embeddings),
                "embedding": _centroid(embeddings),
                "embeddings": embeddings,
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


def extract_face_embedding(image_path: Path, runtime: _ArcFaceRuntime | None = None, dimensions: int = 64) -> list[float] | None:
    if runtime:
        return runtime.extract(image_path)

    cv_embedding = _extract_with_opencv(image_path, dimensions)
    if cv_embedding:
        return cv_embedding
    return None


def _extract_with_opencv(image_path: Path, dimensions: int) -> list[float] | None:
    try:
        import cv2
    except ImportError:
        return None

    image = _read_image_with_opencv(cv2, image_path, cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None

    face_box = _detect_face_with_opencv(cv2, image)
    if face_box is None:
        return None

    x, y, width, height = face_box
    crop = image[y : y + height, x : x + width]

    side = max(8, int(math.sqrt(dimensions)))
    resized = cv2.resize(crop, (side, side), interpolation=cv2.INTER_AREA)
    values = [float(value) / 255 for value in resized.flatten()[:dimensions]]
    return _normalize(values)


def _detect_face_with_opencv(cv2, image) -> tuple[int, int, int, int] | None:
    if not hasattr(cv2, "CascadeClassifier"):
        return None

    original_height, original_width = image.shape[:2]
    scale_to_original = 1.0
    working = image
    max_side = max(original_height, original_width)
    if max_side > 1000:
        scale_to_original = max_side / 1000
        working = cv2.resize(
            image,
            (max(1, int(original_width / scale_to_original)), max(1, int(original_height / scale_to_original))),
            interpolation=cv2.INTER_AREA,
        )

    variants = [working]
    try:
        variants.append(cv2.equalizeHist(working))
    except Exception:
        pass
    try:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        variants.append(clahe.apply(working))
    except Exception:
        pass

    boxes: list[tuple[int, int, int, int]] = []
    for cascade_name in (
        "haarcascade_frontalface_default.xml",
        "haarcascade_frontalface_alt2.xml",
        "haarcascade_profileface.xml",
    ):
        cascade = _load_opencv_cascade(cv2, cascade_name)
        if cascade is None:
            continue
        for variant in variants:
            for scale_factor in (1.05, 1.08, 1.1):
                for min_neighbors in (3, 4, 5):
                    try:
                        faces = cascade.detectMultiScale(
                            variant,
                            scaleFactor=scale_factor,
                            minNeighbors=min_neighbors,
                            minSize=(40, 40),
                        )
                    except Exception:
                        continue
                    boxes.extend(tuple(map(int, face)) for face in faces)

    if not boxes:
        return None

    x, y, width, height = max(boxes, key=lambda item: item[2] * item[3])
    if scale_to_original != 1.0:
        x = int(x * scale_to_original)
        y = int(y * scale_to_original)
        width = int(width * scale_to_original)
        height = int(height * scale_to_original)
    x = max(0, min(x, original_width - 1))
    y = max(0, min(y, original_height - 1))
    width = max(1, min(width, original_width - x))
    height = max(1, min(height, original_height - y))
    return x, y, width, height


def _load_opencv_cascade(cv2, filename: str):
    data_dir = getattr(getattr(cv2, "data", None), "haarcascades", "")
    cascade_path = _opencv_cascade_path(data_dir, filename)
    if not cascade_path.exists():
        return None
    cascade = cv2.CascadeClassifier(str(cascade_path))
    if hasattr(cascade, "empty") and cascade.empty():
        return None
    return cascade


def _opencv_cascade_path(data_dir: str | Path, filename: str, cache_dir: Path | None = None) -> Path:
    source = Path(data_dir) / filename
    if not source.exists():
        return source

    try:
        str(source).encode("ascii")
        return source
    except UnicodeEncodeError:
        pass

    target_dir = cache_dir or Path(tempfile.gettempdir()) / "SmartHomeOpenCVCascades"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / filename
    if not target.exists() or target.stat().st_size != source.stat().st_size:
        shutil.copyfile(source, target)
    return target


class _ArcFaceRuntime:
    def __init__(self) -> None:
        import insightface

        self.app = insightface.app.FaceAnalysis(name="buffalo_l")
        self.app.prepare(ctx_id=-1, det_size=(640, 640), det_thresh=0.5)

    def extract(self, image_path: Path) -> list[float] | None:
        try:
            import cv2
        except ImportError:
            return None

        image = _read_image_with_opencv(cv2, image_path)
        if image is None:
            return None

        faces = self.app.get(image)
        if not faces:
            return None

        face = max(faces, key=_face_area)
        embedding = getattr(face, "normed_embedding", None)
        if embedding is None:
            return None
        return _normalize([float(value) for value in embedding])


def _load_arcface_runtime() -> _ArcFaceRuntime | None:
    try:
        return _ArcFaceRuntime()
    except Exception:
        return None


def _face_area(face: object) -> float:
    bbox = getattr(face, "bbox", None)
    if bbox is None or len(bbox) < 4:
        return 0.0
    return max(0.0, float(bbox[2]) - float(bbox[0])) * max(0.0, float(bbox[3]) - float(bbox[1]))


def _read_image_with_opencv(cv2, image_path: Path, flags: int | None = None):
    try:
        import numpy as np
    except ImportError:
        return cv2.imread(str(image_path), flags) if flags is not None else cv2.imread(str(image_path))

    try:
        data = np.frombuffer(image_path.read_bytes(), dtype=np.uint8)
    except OSError:
        return None
    decode_flags = flags if flags is not None else getattr(cv2, "IMREAD_COLOR", 1)
    return cv2.imdecode(data, decode_flags)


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
