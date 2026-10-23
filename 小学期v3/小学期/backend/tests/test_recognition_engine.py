import sys
import types
import json
import importlib.util
from pathlib import Path

from smart_home.recognition import (
    SmartRecognitionEngine,
    _extract_face_embedding,
    _opencv_cascade_path,
    _read_image_with_opencv,
    resolve_object_weights_path,
)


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


class _NoDetectionResult:
    names = {0: "drone", 1: "fire_extinguisher"}
    boxes = []


class _NoDetectionYOLO:
    def __init__(self, weights_path):
        self.weights_path = weights_path

    def __call__(self, image_path):
        return [_NoDetectionResult()]


class _MixedConfidenceResult:
    names = {0: "drone", 1: "fire_extinguisher"}
    boxes = [_FakeBox(0, 0.49), _FakeBox(1, 0.59), _FakeBox(0, 0.82)]


class _MixedConfidenceYOLO:
    def __init__(self, weights_path):
        self.weights_path = weights_path

    def __call__(self, image_path):
        return [_MixedConfidenceResult()]


class _DuplicateDroneResult:
    names = {0: "drone", 1: "fire_extinguisher"}
    boxes = [_FakeBox(0, 0.91), _FakeBox(0, 0.88)]


class _DuplicateDroneYOLO:
    def __init__(self, weights_path):
        self.weights_path = weights_path

    def __call__(self, image_path):
        return [_DuplicateDroneResult()]


class _CocoHydrantResult:
    names = {10: "fire hydrant"}
    boxes = [_FakeBox(10, 0.95)]


class _PrimaryMissGeneralHydrantYOLO:
    def __init__(self, weights_path):
        self.weights_path = str(weights_path)

    def __call__(self, image_path):
        if "general" in self.weights_path:
            return [_CocoHydrantResult()]
        return [_NoDetectionResult()]


def test_object_weights_resolution_prefers_fine_tuned_run(tmp_path):
    root = tmp_path / "yolo"
    fine_tuned = root / "runs" / "smart-home-objects-v5" / "weights" / "best.pt"
    previous_drone_run = root / "runs" / "smart-home-objects-v4" / "weights" / "best.pt"
    previous_clean_run = root / "runs" / "smart-home-objects-v3" / "weights" / "best.pt"
    previous_run = root / "runs" / "smart-home-objects-v2" / "weights" / "best.pt"
    provided = root / "xiaofangshuanAndMiehuoqi" / "train-4" / "weights" / "best.pt"
    fine_tuned.parent.mkdir(parents=True)
    previous_drone_run.parent.mkdir(parents=True)
    previous_clean_run.parent.mkdir(parents=True)
    previous_run.parent.mkdir(parents=True)
    provided.parent.mkdir(parents=True)
    fine_tuned.write_bytes(b"fine tuned")
    previous_drone_run.write_bytes(b"previous drone")
    previous_clean_run.write_bytes(b"previous clean")
    previous_run.write_bytes(b"previous")
    provided.write_bytes(b"provided")

    assert resolve_object_weights_path(root) == fine_tuned


def test_object_weights_resolution_uses_previous_fine_tuned_run_before_provided_model(tmp_path):
    root = tmp_path / "yolo"
    previous_run = root / "runs" / "smart-home-objects-v4" / "weights" / "best.pt"
    provided = root / "xiaofangshuanAndMiehuoqi" / "train-4" / "weights" / "best.pt"
    previous_run.parent.mkdir(parents=True)
    provided.parent.mkdir(parents=True)
    previous_run.write_bytes(b"previous")
    provided.write_bytes(b"provided")

    assert resolve_object_weights_path(root) == previous_run


def test_object_weights_resolution_falls_back_to_provided_model(tmp_path):
    root = tmp_path / "yolo"
    provided = root / "xiaofangshuanAndMiehuoqi" / "train-4" / "weights" / "best.pt"
    provided.parent.mkdir(parents=True)
    provided.write_bytes(b"provided")

    assert resolve_object_weights_path(root) == provided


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


def test_yolo_model_does_not_fall_back_to_filename_rules_when_no_object_detected(tmp_path, monkeypatch):
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"fake weights")
    fake_module = types.SimpleNamespace(YOLO=_NoDetectionYOLO)
    monkeypatch.setitem(sys.modules, "ultralytics", fake_module)

    image = tmp_path / "drone-upload-camera.jpg"
    image.write_bytes(b"not actually a drone")
    engine = SmartRecognitionEngine(object_weights_path=weights)

    assert engine.detect_objects(str(image)) == []


def test_yolo_detection_filters_low_confidence_and_requested_target(tmp_path, monkeypatch):
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"fake weights")
    fake_module = types.SimpleNamespace(YOLO=_MixedConfidenceYOLO)
    monkeypatch.setitem(sys.modules, "ultralytics", fake_module)

    engine = SmartRecognitionEngine(object_weights_path=weights)

    assert engine.detect_objects(str(tmp_path / "camera-frame.jpg")) == [{"label": "drone", "confidence": 0.82}]
    assert engine.detect_objects(str(tmp_path / "camera-frame.jpg"), target="fire_hydrant") == []


def test_yolo_detection_preserves_multiple_same_label_objects(tmp_path, monkeypatch):
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"fake weights")
    fake_module = types.SimpleNamespace(YOLO=_DuplicateDroneYOLO)
    monkeypatch.setitem(sys.modules, "ultralytics", fake_module)

    engine = SmartRecognitionEngine(object_weights_path=weights)

    assert engine.detect_objects(str(tmp_path / "two-drones.jpg"), target="drone") == [
        {"label": "drone", "confidence": 0.91},
        {"label": "drone", "confidence": 0.88},
    ]


def test_general_coco_model_fills_fire_hydrant_miss_from_custom_model(tmp_path, monkeypatch):
    custom_weights = tmp_path / "custom.pt"
    general_weights = tmp_path / "general.pt"
    custom_weights.write_bytes(b"custom")
    general_weights.write_bytes(b"general")
    fake_module = types.SimpleNamespace(YOLO=_PrimaryMissGeneralHydrantYOLO)
    monkeypatch.setitem(sys.modules, "ultralytics", fake_module)

    engine = SmartRecognitionEngine(
        object_weights_path=custom_weights,
        general_object_weights_path=general_weights,
    )

    assert engine.detect_objects(str(tmp_path / "hydrant.png"), target="fire_hydrant") == [
        {"label": "fire_hydrant", "confidence": 0.95}
    ]


def test_engine_preserves_positional_face_embeddings_argument(tmp_path):
    object_weights = tmp_path / "missing-object.pt"
    face_embeddings = tmp_path / "embeddings.json"
    face_embeddings.write_text(json.dumps({"faces": [{"face_token": "u1", "embedding": [1.0, 0.0]}]}), encoding="utf-8")

    engine = SmartRecognitionEngine(object_weights, face_embeddings)

    assert engine.face_embeddings_path == face_embeddings
    assert engine.general_object_weights_path.name == "yolov8n.pt"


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
                    {"face_token": "zhang", "sample_count": 5, "embedding": [1.0, 0.0, 0.0]},
                    {"face_token": "li", "sample_count": 5, "embedding": [0.0, 1.0, 0.0]},
                ],
            }
        ),
        encoding="utf-8",
    )

    class _FakeFaceRuntime:
        def extract(self, image_path):
            return {
                "zhang-probe.jpg": [1.0, 0.0, 0.0],
                "li-probe.jpg": [0.0, 1.0, 0.0],
            }[image_path.name]

    engine = SmartRecognitionEngine(face_embeddings_path=embeddings_path)
    engine.face_runtime = _FakeFaceRuntime()

    capabilities = engine.capabilities()
    assert capabilities["face_recognition"]["embedding_model_exists"] is True
    assert capabilities["face_recognition"]["demo_fallback"] is False
    assert engine.identify_face_token(str(zhang_image))["face_token"] == "zhang"
    assert engine.identify_face_token(str(li_image))["face_token"] == "li"


def test_engine_rejects_no_face_image_even_if_legacy_embedding_matches(tmp_path, monkeypatch):
    import cv2
    import numpy as np

    class _FakeFaceAnalysis:
        def __init__(self, name):
            self.name = name

        def prepare(self, ctx_id, det_size, det_thresh):
            pass

        def get(self, image):
            return []

    fake_insightface = types.SimpleNamespace(app=types.SimpleNamespace(FaceAnalysis=_FakeFaceAnalysis))
    monkeypatch.setitem(sys.modules, "insightface", fake_insightface)

    blank = tmp_path / "blank-wall.jpg"
    cv2.imwrite(str(blank), np.full((96, 96, 3), 230, dtype=np.uint8))
    embeddings_path = tmp_path / "embeddings.json"
    embeddings_path.write_text(
        json.dumps(
            {
                "pipeline": "insightface_arcface",
                "threshold": 0.7,
                "faces": [
                    {
                        "face_token": "chen",
                        "sample_count": 5,
                        "embedding": _extract_face_embedding(blank),
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    engine = SmartRecognitionEngine(face_embeddings_path=embeddings_path)
    match = engine.identify_face_token(str(blank))

    assert match["face_token"] == "stranger"
    assert match["confidence"] == 0.0
    assert match["reason"] == "no_face_detected"


def test_engine_rejects_ambiguous_high_similarity_face_matches(tmp_path, monkeypatch):
    import cv2
    import numpy as np

    class _FakeFace:
        def __init__(self):
            self.normed_embedding = np.array([1.0, 0.0, 0.0], dtype=float)
            self.bbox = np.array([0, 0, 80, 80], dtype=float)

    class _FakeFaceAnalysis:
        def __init__(self, name):
            self.name = name

        def prepare(self, ctx_id, det_size, det_thresh):
            pass

        def get(self, image):
            return [_FakeFace()]

    fake_insightface = types.SimpleNamespace(app=types.SimpleNamespace(FaceAnalysis=_FakeFaceAnalysis))
    monkeypatch.setitem(sys.modules, "insightface", fake_insightface)

    probe = tmp_path / "visitor.jpg"
    cv2.imwrite(str(probe), np.full((96, 96, 3), 120, dtype=np.uint8))
    embeddings_path = tmp_path / "embeddings.json"
    embeddings_path.write_text(
        json.dumps(
            {
                "pipeline": "insightface_arcface",
                "threshold": 0.7,
                "match_margin": 0.08,
                "faces": [
                    {"face_token": "alice", "sample_count": 5, "embedding": [1.0, 0.0, 0.0]},
                    {"face_token": "bob", "sample_count": 5, "embedding": [0.999, 0.045, 0.0]},
                ],
            }
        ),
        encoding="utf-8",
    )

    engine = SmartRecognitionEngine(face_embeddings_path=embeddings_path)
    match = engine.identify_face_token(str(probe))

    assert match["face_token"] == "stranger"
    assert match["reason"] == "ambiguous_match"


def test_engine_uses_insightface_embedding_runtime_when_available(tmp_path, monkeypatch):
    import cv2
    import numpy as np

    class _FakeFace:
        def __init__(self, embedding, bbox):
            self.normed_embedding = np.array(embedding, dtype=float)
            self.bbox = np.array(bbox, dtype=float)

    class _FakeFaceAnalysis:
        def __init__(self, name):
            self.name = name

        def prepare(self, ctx_id, det_size, det_thresh):
            self.ctx_id = ctx_id

        def get(self, image):
            return [
                _FakeFace([1.0, 0.0, 0.0], [0, 0, 10, 10]),
                _FakeFace([0.0, 1.0, 0.0], [0, 0, 40, 40]),
            ]

    fake_insightface = types.SimpleNamespace(app=types.SimpleNamespace(FaceAnalysis=_FakeFaceAnalysis))
    monkeypatch.setitem(sys.modules, "insightface", fake_insightface)

    probe = tmp_path / "visitor.jpg"
    cv2.imwrite(str(probe), np.full((64, 64, 3), 180, dtype=np.uint8))
    embeddings_path = tmp_path / "embeddings.json"
    embeddings_path.write_text(
        json.dumps(
            {
                "pipeline": "insightface_arcface",
                "threshold": 0.7,
                "faces": [
                    {"face_token": "small-face", "sample_count": 1, "embedding": [1.0, 0.0, 0.0]},
                    {"face_token": "large-face", "sample_count": 1, "embedding": [0.0, 1.0, 0.0]},
                ],
            }
        ),
        encoding="utf-8",
    )

    engine = SmartRecognitionEngine(face_embeddings_path=embeddings_path)

    capabilities = engine.capabilities()
    assert capabilities["face_recognition"]["runtime"] == "insightface_arcface"
    assert capabilities["face_recognition"]["demo_fallback"] is False
    match = engine.identify_face_token(str(probe))
    assert match["face_token"] == "large-face"
    assert match["confidence"] == 1.0


def test_opencv_cascade_path_is_copied_to_ascii_safe_cache_for_unicode_source(tmp_path):
    source_dir = tmp_path / "小学期" / "cv2" / "data"
    source_dir.mkdir(parents=True)
    cascade_file = source_dir / "haarcascade_frontalface_default.xml"
    cascade_file.write_text("<opencv_storage></opencv_storage>", encoding="utf-8")
    cache_dir = tmp_path / "SmartHomeOpenCVCascades"

    safe_path = _opencv_cascade_path(str(source_dir), "haarcascade_frontalface_default.xml", cache_dir)

    assert safe_path == cache_dir / "haarcascade_frontalface_default.xml"
    assert safe_path.exists()
    safe_path.as_posix().encode("ascii")


def test_opencv_image_reader_supports_unicode_image_paths(tmp_path):
    import cv2
    import numpy as np

    image_path = tmp_path / "住户照片" / "正脸.jpg"
    image_path.parent.mkdir()
    ok, encoded = cv2.imencode(".jpg", np.full((32, 32, 3), 180, dtype=np.uint8))
    assert ok
    image_path.write_bytes(encoded.tobytes())

    image = _read_image_with_opencv(cv2, image_path)

    assert image is not None
    assert image.shape[:2] == (32, 32)


def test_train_faces_builds_arcface_embeddings_from_users_folder(tmp_path, monkeypatch):
    import cv2
    import numpy as np

    class _FakeFace:
        def __init__(self):
            self.normed_embedding = np.array([0.0, 1.0, 0.0], dtype=float)
            self.bbox = np.array([0, 0, 64, 64], dtype=float)

    class _FakeFaceAnalysis:
        def __init__(self, name):
            self.name = name

        def prepare(self, ctx_id, det_size, det_thresh):
            pass

        def get(self, image):
            return [_FakeFace()]

    fake_insightface = types.SimpleNamespace(app=types.SimpleNamespace(FaceAnalysis=_FakeFaceAnalysis))
    monkeypatch.setitem(sys.modules, "insightface", fake_insightface)

    users_dir = tmp_path / "users"
    user_dir = users_dir / "user1"
    user_dir.mkdir(parents=True)
    for index in range(5):
        cv2.imwrite(str(user_dir / f"{index + 1}.jpg"), np.full((80, 80, 3), 80 + index, dtype=np.uint8))

    train_faces = _load_train_faces_script()
    train_faces.build_face_artifacts(users_dir, tmp_path / "face_manifest.json", tmp_path / "embeddings.json")
    payload = json.loads((tmp_path / "embeddings.json").read_text(encoding="utf-8"))

    assert payload["pipeline"] == "insightface_arcface"
    assert payload["recommended_samples_per_user"] == 5
    assert payload["threshold"] == 0.72
    assert payload["match_margin"] == 0.08
    assert payload["faces"][0]["face_token"] == "user1"
    assert payload["faces"][0]["sample_count"] == 5
    assert payload["faces"][0]["embedding"] == [0.0, 1.0, 0.0]
    assert payload["faces"][0]["embeddings"] == [[0.0, 1.0, 0.0]] * 5


def _embedding_for_bytes(data: bytes) -> list[float]:
    import hashlib
    import math

    digest = hashlib.sha256(data).digest() + hashlib.sha256(data + b":2").digest()
    values = [byte / 255 for byte in digest]
    norm = math.sqrt(sum(value * value for value in values)) or 1
    return [round(value / norm, 6) for value in values]


def _load_train_faces_script():
    path = Path("yolo/scripts/train_faces.py")
    spec = importlib.util.spec_from_file_location("train_faces", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
