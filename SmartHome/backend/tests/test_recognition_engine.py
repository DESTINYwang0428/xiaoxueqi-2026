import sys
import types
import json

from smart_home.recognition import SmartRecognitionEngine


class _FakeScalar:
    def __init__(self, value):
        self.value = value

    def item(self):
        return self.value


class _FakeBox:
    def __init__(self, cls, conf):
        self.cls = [_FakeScalar(cls)]
        self.conf = [_FakeScalar(conf)]


class _FakeResult:
    names = {1: "drone", 2: "fire_extinguisher"}
    boxes = [_FakeBox(1, 0.87), _FakeBox(2, 0.93)]


class _FakeYOLO:
    def __init__(self, weights_path):
        self.weights_path = weights_path

    def __call__(self, image_path):
        return [_FakeResult()]


def test_engine_uses_ultralytics_when_yolo_weights_exist(tmp_path, monkeypatch):
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"fake weights")
    fake_module = types.SimpleNamespace(YOLO=_FakeYOLO)
    monkeypatch.setitem(sys.modules, "ultralytics", fake_module)

    engine = SmartRecognitionEngine(object_weights_path=weights)

    capabilities = engine.capabilities()
    assert capabilities["recognition_mode"] == "yolo_with_demo_face_fallback"
    assert capabilities["object_detection"]["runtime"] == "ultralytics"
    assert capabilities["object_detection"]["weights_available"] is True

    detections = engine.detect_objects(str(tmp_path / "camera-frame.jpg"))
    assert detections == [
        {"label": "drone", "confidence": 0.87},
        {"label": "fire_extinguisher", "confidence": 0.93},
    ]


def test_engine_identifies_face_from_embedding_model_without_demo_token(tmp_path):
    zhang_image = tmp_path / "zhang-probe.jpg"
    zhang_image.write_bytes(b"same-zhang-face")
    li_image = tmp_path / "li-probe.jpg"
    li_image.write_bytes(b"different-li-face")
    embeddings_path = tmp_path / "embeddings.json"
    embeddings_path.write_text(
        json.dumps(
            {
                "pipeline": "yolo_face_crop_plus_embedding",
                "threshold": 0.9,
                "faces": [
                    {"face_token": "zhang", "sample_count": 1, "embedding": _embedding_for_bytes(b"same-zhang-face")},
                    {"face_token": "li", "sample_count": 1, "embedding": _embedding_for_bytes(b"different-li-face")},
                ],
            }
        ),
        encoding="utf-8",
    )

    engine = SmartRecognitionEngine(face_embeddings_path=embeddings_path)

    capabilities = engine.capabilities()
    assert capabilities["face_recognition"]["embedding_model_exists"] is True
    assert capabilities["face_recognition"]["demo_fallback"] is False
    assert engine.identify_face_token(str(zhang_image))["face_token"] == "zhang"
    assert engine.identify_face_token(str(li_image))["face_token"] == "li"


def _embedding_for_bytes(data: bytes) -> list[float]:
    import hashlib
    import math

    digest = hashlib.sha256(data).digest() + hashlib.sha256(data + b":2").digest()
    values = [byte / 255 for byte in digest]
    norm = math.sqrt(sum(value * value for value in values)) or 1
    return [round(value / norm, 6) for value in values]
