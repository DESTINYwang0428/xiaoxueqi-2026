from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path
from typing import Any


DEMO_RECOGNITION_MODE = "demo_with_yolo_ready_interfaces"
YOLO_RECOGNITION_MODE = "yolo_with_demo_face_fallback"
RECOGNITION_MODE = DEMO_RECOGNITION_MODE
YOLO_OBJECT_LABELS = ["person", "drone", "fire_extinguisher", "fire_hydrant", "light_bulb"]
OBJECT_WEIGHTS_CANDIDATES = (
    Path("yolo/runs/smart-home-objects-v5/weights/best.pt"),
    Path("yolo/runs/smart-home-objects-v4/weights/best.pt"),
    Path("yolo/runs/smart-home-objects-v3/weights/best.pt"),
    Path("yolo/runs/smart-home-objects-v2/weights/best.pt"),
    Path("yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt"),
)
DEFAULT_OBJECT_WEIGHTS_PATH = OBJECT_WEIGHTS_CANDIDATES[0]
DEFAULT_GENERAL_OBJECT_WEIGHTS_PATH = Path("yolo/pretrained/yolov8n.pt")
DEFAULT_FACE_EMBEDDINGS_PATH = Path("yolo/runs/faces/embeddings.json")
DEFAULT_FACE_MATCH_THRESHOLD = 0.82
DEFAULT_FACE_MATCH_MARGIN = 0.08
DEFAULT_OBJECT_CONFIDENCE_THRESHOLD = 0.55
OBJECT_CONFIDENCE_THRESHOLDS = {
    "person": 0.55,
    "drone": 0.70,
    "fire_extinguisher": 0.65,
    "fire_hydrant": 0.65,
    "light_bulb": 0.55,
}
OBJECT_TARGET_ALIASES = {
    "drone": {"drone"},
    "fire_extinguisher": {"fire_extinguisher", "fire_hydrant"},
    "fire_hydrant": {"fire_extinguisher", "fire_hydrant"},
}
OBJECT_LABEL_ALIASES = {
    "uav": "drone",
    "unmanned_aerial_vehicle": "drone",
    "wurenji": "drone",
    "wu_ren_ji": "drone",
    "无人机": "drone",
    "extinguisher": "fire_extinguisher",
    "fireextinguisher": "fire_extinguisher",
    "fire_extinguisher": "fire_extinguisher",
    "miehuoqi": "fire_extinguisher",
    "灭火器": "fire_extinguisher",
    "hydrant": "fire_hydrant",
    "fire_hydrant": "fire_hydrant",
    "xiaofangshuan": "fire_hydrant",
    "消防栓": "fire_hydrant",
    "bulb": "light_bulb",
    "lamp": "light_bulb",
    "light": "light_bulb",
    "light_bulb": "light_bulb",
    "deng": "light_bulb",
    "灯": "light_bulb",
    "human": "person",
    "people": "person",
    "ren": "person",
    "人": "person",
}


def resolve_object_weights_path(root: str | Path | None = None) -> Path:
    if root is None:
        candidates = OBJECT_WEIGHTS_CANDIDATES
    else:
        root_path = Path(root)
        candidates = (
            root_path / "runs" / "smart-home-objects-v5" / "weights" / "best.pt",
            root_path / "runs" / "smart-home-objects-v4" / "weights" / "best.pt",
            root_path / "runs" / "smart-home-objects-v3" / "weights" / "best.pt",
            root_path / "runs" / "smart-home-objects-v2" / "weights" / "best.pt",
            root_path / "xiaofangshuanAndMiehuoqi" / "train-4" / "weights" / "best.pt",
        )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


class SmartRecognitionEngine:
    """YOLO-first recognizer with deterministic demo fallback for unfinished weights."""

    def __init__(
        self,
        object_weights_path: str | Path | None = None,
        face_embeddings_path: str | Path = DEFAULT_FACE_EMBEDDINGS_PATH,
        general_object_weights_path: str | Path | None = None,
    ):
        self.object_weights_path = Path(object_weights_path) if object_weights_path else resolve_object_weights_path()
        self.general_object_weights_path = (
            Path(general_object_weights_path) if general_object_weights_path else DEFAULT_GENERAL_OBJECT_WEIGHTS_PATH
        )
        self.face_embeddings_path = Path(face_embeddings_path)
        self.object_model = self._load_yolo_model(self.object_weights_path)
        self.general_object_model = self._load_yolo_model(self.general_object_weights_path)
        self.face_embedding_model = self._load_face_embedding_model()
        self.face_runtime = self._load_face_runtime() if self.face_embedding_model else None
        self.recognition_mode = YOLO_RECOGNITION_MODE if self.object_model else DEMO_RECOGNITION_MODE
        self.object_runtime = "ultralytics" if self.object_model else "demo_fallback"
        self.face_runtime_name = "insightface_arcface" if self.face_runtime else "opencv_demo_embedding"

    def capabilities(self) -> dict[str, object]:
        return {
            "recognition_mode": self.recognition_mode,
            "object_detection": {
                "model_family": "YOLO",
                "weights_path": self.object_weights_path.as_posix(),
                "general_weights_path": self.general_object_weights_path.as_posix(),
                "preferred_weights_path": OBJECT_WEIGHTS_CANDIDATES[0].as_posix(),
                "fallback_weights_path": OBJECT_WEIGHTS_CANDIDATES[-1].as_posix(),
                "candidate_weights_paths": [path.as_posix() for path in OBJECT_WEIGHTS_CANDIDATES],
                "labels": YOLO_OBJECT_LABELS,
                "active_targets": ["drone", "fire_extinguisher", "fire_hydrant"],
                "confidence_thresholds": OBJECT_CONFIDENCE_THRESHOLDS,
                "target_aliases": {key: sorted(value) for key, value in OBJECT_TARGET_ALIASES.items()},
                "training_config": "yolo/data/smart_home.yaml",
                "fine_tuned_run": "yolo/runs/smart-home-objects-v5",
                "provided_model_dir": "yolo/xiaofangshuanAndMiehuoqi",
                "weights_available": self.object_weights_path.exists(),
                "general_weights_available": self.general_object_weights_path.exists(),
                "runtime": self.object_runtime,
                "general_runtime": "ultralytics" if self.general_object_model else "unavailable",
                "demo_fallback": self.object_model is None,
            },
            "face_recognition": {
                "pipeline": "InsightFace ArcFace embedding match with strict no-face rejection",
                "enroll_endpoint": "/api/recognition/faces/enroll",
                "identify_endpoint": "/api/recognition/faces/identify",
                "embedding_model_path": self.face_embeddings_path.as_posix(),
                "embedding_model_exists": self.face_embeddings_path.exists(),
                "runtime": self.face_runtime_name,
                "match_threshold": self._face_match_threshold(),
                "match_margin": self._face_match_margin(),
                "recommended_samples_per_user": 5,
                "dataset_layout": {
                    "white_list": "users/user1/*.jpg, users/user2/*.jpg",
                    "test_images": "test/test_user1.jpg, test/stranger.jpg",
                },
                "demo_fallback": self.face_embedding_model is None,
            },
        }

    def reload_face_embeddings(self) -> bool:
        self.face_embedding_model = self._load_face_embedding_model()
        self.face_runtime = self._load_face_runtime() if self.face_embedding_model else None
        self.face_runtime_name = "insightface_arcface" if self.face_runtime else "opencv_demo_embedding"
        return self.face_embedding_model is not None

    def detect_objects(self, image_path: str, target: str | None = None) -> list[dict[str, float | str]]:
        if self.object_model:
            detections = self._detect_with_yolo(self.object_model, image_path)
            filtered = _filter_object_detections(detections, target)
            return _merge_detections(filtered, self._detect_fire_hydrant_with_general_model(image_path, target))

        filtered = _filter_object_detections(self._detect_with_demo_rules(image_path), target)
        return _merge_detections(filtered, self._detect_fire_hydrant_with_general_model(image_path, target))

    def identify_face_token(self, image_path: str, fallback_token: str | None = None) -> dict[str, float | str]:
        if fallback_token:
            return {"face_token": fallback_token, "confidence": 0.96}

        if self.face_embedding_model:
            match = self._identify_with_face_embeddings(image_path)
            if match:
                return match

        name = Path(image_path).name.lower()
        if "zhang" in name or "张" in name:
            return {"face_token": "zhang", "confidence": 0.94}
        if "li" in name or "李" in name:
            return {"face_token": "li", "confidence": 0.94}
        if "wang" in name or "王" in name:
            return {"face_token": "wang", "confidence": 0.92}
        return {"face_token": "stranger", "confidence": 0.62}

    def _load_yolo_model(self, weights_path: Path) -> Any | None:
        if not weights_path.exists():
            return None
        try:
            from ultralytics import YOLO
        except ImportError:
            return None
        return YOLO(str(weights_path))

    def _load_face_embedding_model(self) -> dict[str, Any] | None:
        if not self.face_embeddings_path.exists():
            return None
        try:
            data = json.loads(self.face_embeddings_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        faces = data.get("faces")
        if not isinstance(faces, list) or not faces:
            return None
        return data

    def _load_face_runtime(self) -> _InsightFaceRuntime | None:
        try:
            return _InsightFaceRuntime()
        except Exception:
            return None

    def _detect_with_yolo(self, model: Any, image_path: str) -> list[dict[str, float | str]]:
        detections: list[dict[str, float | str]] = []
        try:
            results = model(image_path, verbose=False)
        except TypeError:
            results = model(image_path)
        for result in results:
            names = getattr(result, "names", getattr(model, "names", {}))
            for box in getattr(result, "boxes", []):
                cls_index = int(_scalar_value(getattr(box, "cls", 0)))
                confidence = round(float(_scalar_value(getattr(box, "conf", 0.0))), 4)
                label = _normalize_object_label(str(names.get(cls_index, cls_index)))
                if label in YOLO_OBJECT_LABELS:
                    detections.append({"label": label, "confidence": confidence})
        return detections

    def _detect_fire_hydrant_with_general_model(
        self, image_path: str, target: str | None
    ) -> list[dict[str, float | str]]:
        if not self.general_object_model or not _target_allows_fire_hydrant(target):
            return []
        return [
            detection
            for detection in _filter_object_detections(
                self._detect_with_yolo(self.general_object_model, image_path),
                "fire_hydrant",
            )
            if detection["label"] == "fire_hydrant"
        ]

    def _identify_with_face_embeddings(self, image_path: str) -> dict[str, float | str] | None:
        probe = self._extract_probe_embedding(Path(image_path))
        if probe is None:
            return {"face_token": "stranger", "confidence": 0.0, "reason": "no_face_detected"}

        threshold = self._face_match_threshold()
        margin = self._face_match_margin()
        scores: list[tuple[float, str]] = []
        for face in self.face_embedding_model.get("faces", []):
            token = face.get("face_token")
            if not token:
                continue
            embeddings = _face_embeddings(face)
            if not embeddings:
                continue
            score = max(_cosine_similarity(probe, embedding) for embedding in embeddings)
            scores.append((score, str(token)))

        if not scores:
            return {"face_token": "stranger", "confidence": 0.0, "reason": "no_registered_faces"}

        scores.sort(key=lambda item: item[0], reverse=True)
        best_score, best_token = scores[0]
        second_score = scores[1][0] if len(scores) > 1 else -1.0

        if best_score >= threshold:
            if second_score >= 0 and best_score - second_score < margin:
                candidates = [
                    {"face_token": token, "confidence": round(max(score, 0.0), 4)}
                    for score, token in scores
                    if score >= threshold and best_score - score < margin
                ]
                return {
                    "face_token": "stranger",
                    "confidence": round(max(best_score, 0.0), 4),
                    "reason": "ambiguous_match",
                    "candidate": best_token,
                    "candidates": candidates,
                    "second_best_delta": round(best_score - second_score, 4),
                }
            return {"face_token": best_token, "confidence": round(best_score, 4), "reason": "matched"}
        return {"face_token": "stranger", "confidence": round(max(best_score, 0.0), 4), "reason": "below_threshold"}

    def _extract_probe_embedding(self, image_path: Path) -> list[float] | None:
        if self.face_runtime:
            try:
                return self.face_runtime.extract(image_path)
            except Exception:
                return None
        return _extract_face_embedding(image_path, require_detected_face=True)

    def _face_match_threshold(self) -> float:
        if not self.face_embedding_model:
            return DEFAULT_FACE_MATCH_THRESHOLD
        return float(self.face_embedding_model.get("threshold", DEFAULT_FACE_MATCH_THRESHOLD))

    def _face_match_margin(self) -> float:
        if not self.face_embedding_model:
            return DEFAULT_FACE_MATCH_MARGIN
        return float(self.face_embedding_model.get("match_margin", DEFAULT_FACE_MATCH_MARGIN))

    def _detect_with_demo_rules(self, image_path: str) -> list[dict[str, float | str]]:
        name = Path(image_path).name.lower()
        detections: list[dict[str, float | str]] = []

        if any(token in name for token in ("bulb", "lamp", "light", "deng", "灯")):
            detections.append({"label": "light_bulb", "confidence": 0.92})
        if any(token in name for token in ("person", "people", "human", "ren", "人")):
            detections.append({"label": "person", "confidence": 0.88})
        if any(token in name for token in ("drone", "uav", "wurenji", "wu-ren-ji", "无人机")):
            detections.append({"label": "drone", "confidence": 0.9})
        if any(token in name for token in ("extinguisher", "fire-extinguisher", "fire_extinguisher", "miehuoqi", "灭火器")):
            detections.append({"label": "fire_extinguisher", "confidence": 0.91})
        if any(token in name for token in ("hydrant", "fire-hydrant", "fire_hydrant", "xiaofangshuan", "消防栓")):
            detections.append({"label": "fire_hydrant", "confidence": 0.89})

        if not detections:
            detections.append({"label": "person", "confidence": 0.74})
        return detections


def _scalar_value(value: Any) -> float:
    if isinstance(value, (list, tuple)):
        return _scalar_value(value[0])
    if hasattr(value, "item"):
        return float(value.item())
    return float(value)


def _filter_object_detections(
    detections: list[dict[str, float | str]], target: str | None = None
) -> list[dict[str, float | str]]:
    allowed_labels = _labels_for_target(target)
    filtered: list[dict[str, float | str]] = []
    for detection in detections:
        label = _normalize_object_label(str(detection.get("label", "")))
        if label not in YOLO_OBJECT_LABELS:
            continue
        confidence = float(detection.get("confidence", 0.0))
        threshold = OBJECT_CONFIDENCE_THRESHOLDS.get(label, DEFAULT_OBJECT_CONFIDENCE_THRESHOLD)
        if confidence < threshold:
            continue
        if allowed_labels is not None and label not in allowed_labels:
            continue
        filtered.append({"label": label, "confidence": round(confidence, 4)})
    return filtered


def _merge_detections(
    primary: list[dict[str, float | str]],
    fallback: list[dict[str, float | str]],
) -> list[dict[str, float | str]]:
    merged = list(primary)
    for item in fallback:
        label = str(item["label"])
        matching_indices = [index for index, existing in enumerate(merged) if str(existing["label"]) == label]
        if not matching_indices:
            merged.append(item)
            continue
        best_index = max(matching_indices, key=lambda index: float(merged[index]["confidence"]))
        if float(item["confidence"]) > float(merged[best_index]["confidence"]):
            merged[best_index] = item
    return merged


def _target_allows_fire_hydrant(target: str | None) -> bool:
    allowed = _labels_for_target(target)
    return allowed is None or "fire_hydrant" in allowed


def _labels_for_target(target: str | None) -> set[str] | None:
    if not target:
        return None
    label = _normalize_object_label(target)
    if label in OBJECT_TARGET_ALIASES:
        return OBJECT_TARGET_ALIASES[label]
    if label in YOLO_OBJECT_LABELS:
        return {label}
    return None


def _normalize_object_label(label: str) -> str:
    normalized = label.strip().lower().replace("-", "_").replace(" ", "_")
    return OBJECT_LABEL_ALIASES.get(normalized, normalized)


def _face_embeddings(face: dict[str, Any]) -> list[list[float]]:
    embeddings = face.get("embeddings")
    if isinstance(embeddings, list):
        parsed = []
        for embedding in embeddings:
            if isinstance(embedding, list):
                parsed.append([float(value) for value in embedding])
        if parsed:
            return parsed

    embedding = face.get("embedding")
    if isinstance(embedding, list):
        return [[float(value) for value in embedding]]
    return []


class _InsightFaceRuntime:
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


def _face_area(face: Any) -> float:
    bbox = getattr(face, "bbox", None)
    if bbox is None or len(bbox) < 4:
        return 0.0
    return max(0.0, float(bbox[2]) - float(bbox[0])) * max(0.0, float(bbox[3]) - float(bbox[1]))


def _extract_face_embedding(image_path: Path, dimensions: int = 64, require_detected_face: bool = False) -> list[float] | None:
    cv_embedding = _extract_with_opencv(image_path, dimensions, require_detected_face=require_detected_face)
    if cv_embedding:
        return cv_embedding
    if require_detected_face:
        return None
    data = image_path.read_bytes()
    digest = hashlib.sha256(data).digest() + hashlib.sha256(data + b":2").digest()
    values = [(byte / 255) for byte in digest[:dimensions]]
    return _normalize(values)


def _extract_with_opencv(image_path: Path, dimensions: int, require_detected_face: bool = False) -> list[float] | None:
    try:
        import cv2
    except ImportError:
        return None

    image = _read_image_with_opencv(cv2, image_path, cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None

    crop = image
    face_box = _detect_face_with_opencv(cv2, image)
    face_detected = face_box is not None
    if face_box is not None:
        x, y, width, height = face_box
        crop = image[y : y + height, x : x + width]

    if require_detected_face and not face_detected:
        return None

    side = max(8, int(math.sqrt(dimensions)))
    resized = cv2.resize(crop, (side, side), interpolation=cv2.INTER_AREA)
    values = [float(value) / 255 for value in resized.flatten()[:dimensions]]
    return _normalize(values)


def _detect_face_with_opencv(cv2: Any, image: Any) -> tuple[int, int, int, int] | None:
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


def _read_image_with_opencv(cv2: Any, image_path: Path, flags: int | None = None) -> Any | None:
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


def _load_opencv_cascade(cv2: Any, filename: str) -> Any | None:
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


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    length = min(len(left), len(right))
    if length == 0:
        return 0.0
    return sum(left[index] * right[index] for index in range(length))


def _normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [round(value / norm, 6) for value in values]


DemoRecognitionEngine = SmartRecognitionEngine
