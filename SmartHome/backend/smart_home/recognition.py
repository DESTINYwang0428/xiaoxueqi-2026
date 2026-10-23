from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any


DEMO_RECOGNITION_MODE = "demo_with_yolo_ready_interfaces"
YOLO_RECOGNITION_MODE = "yolo_with_demo_face_fallback"
RECOGNITION_MODE = DEMO_RECOGNITION_MODE
YOLO_OBJECT_LABELS = ["person", "drone", "fire_extinguisher", "fire_hydrant", "light_bulb"]
DEFAULT_OBJECT_WEIGHTS_PATH = Path("yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt")
DEFAULT_FACE_EMBEDDINGS_PATH = Path("yolo/runs/faces/embeddings.json")


class SmartRecognitionEngine:
    """YOLO-first recognizer with deterministic demo fallback for unfinished weights."""

    def __init__(
        self,
        object_weights_path: str | Path = DEFAULT_OBJECT_WEIGHTS_PATH,
        face_embeddings_path: str | Path = DEFAULT_FACE_EMBEDDINGS_PATH,
    ):
        self.object_weights_path = Path(object_weights_path)
        self.face_embeddings_path = Path(face_embeddings_path)
        self.object_model = self._load_yolo_model()
        self.face_embedding_model = self._load_face_embedding_model()
        self.recognition_mode = YOLO_RECOGNITION_MODE if self.object_model else DEMO_RECOGNITION_MODE
        self.object_runtime = "ultralytics" if self.object_model else "demo_fallback"

    def capabilities(self) -> dict[str, object]:
        return {
            "recognition_mode": self.recognition_mode,
            "object_detection": {
                "model_family": "YOLO",
                "weights_path": self.object_weights_path.as_posix(),
                "labels": YOLO_OBJECT_LABELS,
                "active_targets": ["drone", "fire_extinguisher", "fire_hydrant"],
                "training_config": "yolo/data/smart_home.yaml",
                "provided_model_dir": "yolo/xiaofangshuanAndMiehuoqi",
                "weights_available": self.object_weights_path.exists(),
                "runtime": self.object_runtime,
                "demo_fallback": self.object_model is None,
            },
            "face_recognition": {
                "pipeline": "YOLO face crop + face embedding match",
                "enroll_endpoint": "/api/recognition/faces/enroll",
                "identify_endpoint": "/api/recognition/faces/identify",
                "embedding_model_path": self.face_embeddings_path.as_posix(),
                "embedding_model_exists": self.face_embeddings_path.exists(),
                "demo_fallback": self.face_embedding_model is None,
            },
        }

    def detect_objects(self, image_path: str) -> list[dict[str, float | str]]:
        if self.object_model:
            detections = self._detect_with_yolo(image_path)
            if detections:
                return detections

        return self._detect_with_demo_rules(image_path)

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

    def _load_yolo_model(self) -> Any | None:
        if not self.object_weights_path.exists():
            return None
        try:
            from ultralytics import YOLO
        except ImportError:
            return None
        return YOLO(str(self.object_weights_path))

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

    def _detect_with_yolo(self, image_path: str) -> list[dict[str, float | str]]:
        detections: list[dict[str, float | str]] = []
        results = self.object_model(image_path)
        for result in results:
            names = getattr(result, "names", getattr(self.object_model, "names", {}))
            for box in getattr(result, "boxes", []):
                cls_index = int(_scalar_value(getattr(box, "cls", 0)))
                confidence = round(float(_scalar_value(getattr(box, "conf", 0.0))), 4)
                label = str(names.get(cls_index, cls_index))
                if label in YOLO_OBJECT_LABELS:
                    detections.append({"label": label, "confidence": confidence})
        return detections

    def _identify_with_face_embeddings(self, image_path: str) -> dict[str, float | str] | None:
        probe = _extract_face_embedding(Path(image_path))
        threshold = float(self.face_embedding_model.get("threshold", 0.9))
        best_token = "stranger"
        best_score = -1.0

        for face in self.face_embedding_model.get("faces", []):
            embedding = face.get("embedding")
            token = face.get("face_token")
            if not token or not isinstance(embedding, list):
                continue
            score = _cosine_similarity(probe, [float(value) for value in embedding])
            if score > best_score:
                best_score = score
                best_token = str(token)

        if best_score >= threshold:
            return {"face_token": best_token, "confidence": round(best_score, 4)}
        return {"face_token": "stranger", "confidence": round(max(best_score, 0.0), 4)}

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


def _extract_face_embedding(image_path: Path, dimensions: int = 64) -> list[float]:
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


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    length = min(len(left), len(right))
    if length == 0:
        return 0.0
    return sum(left[index] * right[index] for index in range(length))


def _normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [round(value / norm, 6) for value in values]


DemoRecognitionEngine = SmartRecognitionEngine
