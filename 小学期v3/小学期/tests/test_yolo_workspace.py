from pathlib import Path
import importlib.util
import json
import sys
import types
import zipfile


def test_yolo_workspace_contains_training_contract():
    root = Path("yolo")

    assert (root / "README.md").exists()
    assert (root / "data" / "smart_home.yaml").exists()
    assert (root / "scripts" / "bootstrap_objects_from_uploads.py").exists()
    assert (root / "scripts" / "curate_objects_dataset.py").exists()
    assert (root / "scripts" / "train_objects.py").exists()
    assert (root / "scripts" / "train_faces.py").exists()
    assert (root / "scripts" / "validate_objects.py").exists()
    assert (root / "scripts" / "import_objects.py").exists()
    assert (root / "scripts" / "source_audit.py").exists()

    data_yaml = (root / "data" / "smart_home.yaml").read_text(encoding="utf-8")
    assert "person" in data_yaml
    assert "drone" in data_yaml
    assert "fire_extinguisher" in data_yaml
    assert "light_bulb" in data_yaml

    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "smart-home-objects-v5/weights/best.pt" in readme
    assert "人脸识别数据" in readme
    assert "drone" in readme
    assert "fire_extinguisher" in readme
    assert "/api/recognition/faces/enroll" in readme


def test_yolo_dataset_source_manifest_tracks_drone_and_extinguisher_sources():
    manifest = Path("yolo/data/dataset_sources.json")

    assert manifest.exists()
    content = manifest.read_text(encoding="utf-8")
    assert "drone" in content
    assert "fire_extinguisher" in content
    assert "license_check_required" in content
    assert "Roboflow" in content or "Hugging Face" in content


def test_train_faces_writes_embedding_model_for_image_matching(tmp_path, monkeypatch):
    script = _load_train_faces_script()
    monkeypatch.setattr(script, "_load_arcface_runtime", lambda: None)

    def _fake_embedding(image_path, runtime=None):
        if image_path.parent.name == "zhang":
            return [1.0, *([0.0] * 63)]
        return [0.0, 1.0, *([0.0] * 62)]

    monkeypatch.setattr(script, "extract_face_embedding", _fake_embedding)
    raw_dir = tmp_path / "faces" / "raw"
    (raw_dir / "zhang").mkdir(parents=True)
    (raw_dir / "li").mkdir(parents=True)
    (raw_dir / "zhang" / "sample-a.jpg").write_bytes(b"same-zhang-face")
    (raw_dir / "li" / "sample-a.jpg").write_bytes(b"different-li-face")
    manifest_path = tmp_path / "runs" / "faces" / "face_manifest.json"
    embeddings_path = tmp_path / "runs" / "faces" / "embeddings.json"

    payload = script.build_face_artifacts(raw_dir, manifest_path, embeddings_path)

    assert payload["sample_count"] == 2
    assert payload["embedding_model_path"] == embeddings_path.as_posix()
    embeddings = json.loads(embeddings_path.read_text(encoding="utf-8"))
    assert embeddings["pipeline"] == "yolo_face_crop_plus_embedding"
    assert embeddings["threshold"] > 0
    assert {face["face_token"] for face in embeddings["faces"]} == {"zhang", "li"}
    assert all(len(face["embedding"]) >= 32 for face in embeddings["faces"])


def test_validate_objects_reports_class_coverage_and_training_gate(tmp_path):
    script = _load_validate_objects_script()
    dataset_root = tmp_path / "smart-home-objects"
    for split in ("train", "val"):
        (dataset_root / "images" / split).mkdir(parents=True)
        (dataset_root / "labels" / split).mkdir(parents=True)

    (dataset_root / "images" / "train" / "drone.jpg").write_bytes(b"jpg")
    (dataset_root / "labels" / "train" / "drone.txt").write_text("1 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    (dataset_root / "images" / "train" / "extinguisher.jpg").write_bytes(b"jpg")
    (dataset_root / "labels" / "train" / "extinguisher.txt").write_text("2 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    (dataset_root / "images" / "val" / "drone.jpg").write_bytes(b"jpg")
    (dataset_root / "labels" / "val" / "drone.txt").write_text("1 0.5 0.5 0.2 0.2\n", encoding="utf-8")

    report = script.validate_object_dataset(dataset_root)

    assert report["splits"]["train"]["annotations"]["drone"] == 1
    assert report["splits"]["train"]["annotations"]["fire_extinguisher"] == 1
    assert report["splits"]["val"]["annotations"]["drone"] == 1
    assert report["splits"]["val"]["annotations"]["fire_extinguisher"] == 0
    assert report["required_labels"] == ["drone", "fire_extinguisher"]
    assert report["ready_for_training"] is False
    assert "val:fire_extinguisher" in report["missing_required_coverage"]


def test_train_objects_refuses_incomplete_required_class_coverage(tmp_path):
    script = _load_train_objects_script()
    dataset_root = tmp_path / "smart-home-objects"
    for split in ("train", "val"):
        (dataset_root / "images" / split).mkdir(parents=True)
        (dataset_root / "labels" / split).mkdir(parents=True)
    (dataset_root / "images" / "train" / "drone.jpg").write_bytes(b"jpg")
    (dataset_root / "labels" / "train" / "drone.txt").write_text("1 0.5 0.5 0.2 0.2\n", encoding="utf-8")

    data_yaml = tmp_path / "smart_home.yaml"
    data_yaml.write_text(
        f"path: {dataset_root.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: person\n  1: drone\n  2: fire_extinguisher\n  3: light_bulb\n",
        encoding="utf-8",
    )

    try:
        script.ensure_dataset_ready(data_yaml)
    except SystemExit as exc:
        message = str(exc)
    else:
        raise AssertionError("expected incomplete dataset to stop training")

    assert "train:fire_extinguisher" in message
    assert "val:drone" in message


def test_train_objects_resolves_relative_dataset_path_from_yaml_location(tmp_path):
    script = _load_train_objects_script()
    data_dir = tmp_path / "yolo" / "data"
    dataset_root = tmp_path / "yolo" / "datasets" / "smart-home-objects"
    data_dir.mkdir(parents=True)
    dataset_root.mkdir(parents=True)
    data_yaml = data_dir / "smart_home.yaml"
    data_yaml.write_text("path: ../datasets/smart-home-objects\n", encoding="utf-8")

    assert script._dataset_root_from_yaml(data_yaml).resolve() == dataset_root.resolve()


def test_train_objects_resolves_project_relative_dataset_path(tmp_path, monkeypatch):
    script = _load_train_objects_script()
    project_root = tmp_path / "project"
    data_dir = project_root / "yolo" / "data"
    dataset_root = project_root / "yolo" / "datasets" / "smart-home-objects"
    data_dir.mkdir(parents=True)
    dataset_root.mkdir(parents=True)
    data_yaml = data_dir / "smart_home.yaml"
    data_yaml.write_text("path: yolo/datasets/smart-home-objects\n", encoding="utf-8")
    monkeypatch.chdir(project_root)

    assert script._dataset_root_from_yaml(data_yaml).resolve() == dataset_root.resolve()


def test_import_objects_maps_external_yolo_export_into_training_contract(tmp_path):
    importer = _load_import_objects_script()
    validator = _load_validate_objects_script()
    source = tmp_path / "external-export"
    target = tmp_path / "smart-home-objects"
    for split in ("train", "val"):
        (source / "images" / split).mkdir(parents=True)
        (source / "labels" / split).mkdir(parents=True)
        (source / "images" / split / "sample.jpg").write_bytes(f"{split} image".encode())
        (source / "labels" / split / "sample.txt").write_text(
            "0 0.5 0.5 0.2 0.2\n1 0.4 0.4 0.3 0.3\n",
            encoding="utf-8",
        )
    source.joinpath("data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\nnames:\n  0: UAV\n  1: fire-extinguisher\n",
        encoding="utf-8",
    )

    summary = importer.import_yolo_export(source, target)

    assert summary["imported_images"] == 2
    assert summary["imported_labels"] == 2
    assert summary["class_mapping"] == {"0": 1, "1": 2}
    train_label = (target / "labels" / "train" / "sample.txt").read_text(encoding="utf-8")
    assert train_label == "1 0.5 0.5 0.2 0.2\n2 0.4 0.4 0.3 0.3\n"
    report = validator.validate_object_dataset(target)
    assert report["ready_for_training"] is True


def test_import_objects_accepts_zipped_yolo_export(tmp_path):
    importer = _load_import_objects_script()
    export_root = tmp_path / "export-root" / "dataset"
    target = tmp_path / "smart-home-objects"
    for split in ("train", "val"):
        (export_root / "images" / split).mkdir(parents=True)
        (export_root / "labels" / split).mkdir(parents=True)
        (export_root / "images" / split / "sample.jpg").write_bytes(f"{split} image".encode())
        (export_root / "labels" / split / "sample.txt").write_text(
            "0 0.5 0.5 0.2 0.2\n1 0.4 0.4 0.3 0.3\n",
            encoding="utf-8",
        )
    (export_root / "data.yaml").write_text("names: [drone, extinguisher]\n", encoding="utf-8")
    archive_path = tmp_path / "dataset.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        for path in export_root.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(tmp_path / "export-root"))

    summary = importer.import_yolo_export(archive_path, target)

    assert summary["imported_images"] == 2
    assert summary["class_mapping"] == {"0": 1, "1": 2}
    assert (target / "labels" / "val" / "sample.txt").read_text(encoding="utf-8").startswith("1 ")


def test_import_objects_accepts_utf8_bom_data_yaml_from_windows_tools(tmp_path):
    importer = _load_import_objects_script()
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text("\ufeffnames:\n  0: UAV\n  1: fire-extinguisher\n", encoding="utf-8")

    assert importer._class_mapping(data_yaml) == {0: 1, 1: 2}


def test_import_objects_accepts_utf8_bom_label_files_from_windows_tools(tmp_path):
    importer = _load_import_objects_script()
    label_file = tmp_path / "sample.txt"
    label_file.write_text("\ufeff0 0.5 0.5 0.2 0.2\n1 0.4 0.4 0.3 0.3\n", encoding="utf-8")

    remapped, skipped = importer._remap_label_file(label_file, {0: 1, 1: 2})

    assert skipped == []
    assert remapped == "1 0.5 0.5 0.2 0.2\n2 0.4 0.4 0.3 0.3\n"


def test_bootstrap_objects_from_uploads_creates_augmented_yolo_samples(tmp_path, monkeypatch):
    import cv2
    import numpy as np

    class _FakeScalar:
        def __init__(self, value):
            self.value = value

        def item(self):
            return self.value

    class _FakeBox:
        def __init__(self, cls, conf, xywhn):
            self.cls = [_FakeScalar(cls)]
            self.conf = [_FakeScalar(conf)]
            self.xywhn = [list(xywhn)]

    class _FakeResult:
        names = {0: "drone", 1: "fire_extinguisher"}

        def __init__(self, boxes):
            self.boxes = boxes

    class _FakeYOLO:
        def __init__(self, weights):
            self.weights = weights

        def __call__(self, image_path, verbose=False):
            name = Path(image_path).name
            if "drone" in name:
                return [_FakeResult([_FakeBox(0, 0.93, (0.25, 0.5, 0.2, 0.2))])]
            if "fire" in name:
                return [_FakeResult([_FakeBox(1, 0.91, (0.5, 0.4, 0.3, 0.3))])]
            return [_FakeResult([_FakeBox(0, 0.2, (0.5, 0.5, 0.2, 0.2))])]

    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=_FakeYOLO))

    source = tmp_path / "uploads"
    source.mkdir()
    for name in ("yard-drone.jpg", "hall-fire.jpg", "low-confidence.jpg"):
        ok = cv2.imwrite(str(source / name), np.full((80, 120, 3), 180, dtype=np.uint8))
        assert ok

    bootstrap = _load_bootstrap_objects_script()
    summary = bootstrap.bootstrap_from_uploads(
        source_dir=source,
        target_dir=tmp_path / "dataset",
        weights_path=tmp_path / "best.pt",
        min_confidence={"drone": 0.85, "fire_extinguisher": 0.85},
        val_ratio=0.0,
        augmentations=("flip", "bright"),
    )

    assert summary["accepted_images"] == 2
    assert summary["annotations"]["drone"] == 3
    assert summary["annotations"]["fire_extinguisher"] == 3
    train_labels = sorted((tmp_path / "dataset" / "labels" / "train").glob("*.txt"))
    assert len(train_labels) == 6
    assert any(label.read_text(encoding="utf-8").startswith("1 ") for label in train_labels)
    assert any(label.read_text(encoding="utf-8").startswith("2 ") for label in train_labels)

    flipped = tmp_path / "dataset" / "labels" / "train" / "yard-drone__flip.txt"
    assert flipped.exists()
    parts = flipped.read_text(encoding="utf-8").split()
    assert parts[0] == "1"
    assert parts[1] == "0.750000"


def test_bootstrap_xywhn_parser_accepts_ultralytics_nested_tensors():
    bootstrap = _load_bootstrap_objects_script()

    class _TensorLike:
        def tolist(self):
            return [[0.25, 0.5, 0.2, 0.2]]

    class _Box:
        xywhn = _TensorLike()

    assert bootstrap._xywhn(_Box()) == [0.25, 0.5, 0.2, 0.2]


def test_bootstrap_target_paths_keep_image_and_label_stems_in_sync(tmp_path):
    bootstrap = _load_bootstrap_objects_script()
    target = tmp_path / "dataset"
    (target / "images" / "train").mkdir(parents=True)
    (target / "labels" / "train").mkdir(parents=True)
    first_image, _ = bootstrap._target_paths(target, "train", tmp_path / "sample.jpg", "original")
    first_image.write_bytes(b"existing")

    image_path, label_path = bootstrap._target_paths(target, "train", tmp_path / "sample.jpg", "original")

    assert image_path.stem == label_path.stem
    assert image_path.name == f"{first_image.stem}-2.jpg"
    assert label_path.name == f"{first_image.stem}-2.txt"


def test_curate_objects_relabels_live_camera_as_background_and_targets_by_filename(tmp_path):
    curator = _load_curate_objects_script()
    dataset = tmp_path / "dataset"
    label_dir = dataset / "labels" / "train"
    label_dir.mkdir(parents=True)
    (label_dir / "door-camera-live-001.txt").write_text("2 0.5 0.5 0.4 0.4\n", encoding="utf-8")
    (label_dir / "fire-hydrant-upload-camera-001.txt").write_text("1 0.4 0.4 0.3 0.3\n", encoding="utf-8")
    (label_dir / "drone-upload-camera-001.txt").write_text("2 0.2 0.2 0.1 0.1\n", encoding="utf-8")

    summary = curator.curate_existing_labels(dataset)

    assert summary["background_labels_cleared"] == 1
    assert summary["target_labels_rewritten"] == 2
    assert (label_dir / "door-camera-live-001.txt").read_text(encoding="utf-8") == ""
    assert (label_dir / "fire-hydrant-upload-camera-001.txt").read_text(encoding="utf-8").startswith("2 ")
    assert (label_dir / "drone-upload-camera-001.txt").read_text(encoding="utf-8").startswith("1 ")


def test_curate_objects_adds_target_named_upload_with_augmented_labels(tmp_path):
    import cv2
    import numpy as np

    curator = _load_curate_objects_script()
    source = tmp_path / "uploads"
    source.mkdir()
    ok = cv2.imwrite(str(source / "new-drone-upload-camera.jpg"), np.full((80, 120, 3), 180, dtype=np.uint8))
    assert ok
    dataset = tmp_path / "dataset"

    summary = curator.add_target_named_uploads(
        source_dir=source,
        dataset_root=dataset,
        max_per_class=4,
        val_ratio=0.0,
        augmentations=("flip",),
        bbox_provider=lambda path: [0.25, 0.5, 0.2, 0.2],
    )

    assert summary["added_images"] == 2
    labels = sorted((dataset / "labels" / "train").glob("*.txt"))
    assert len(labels) == 2
    assert all(label.read_text(encoding="utf-8").startswith("1 ") for label in labels)
    flipped = dataset / "labels" / "train" / "new-drone-upload-camera__flip.txt"
    assert flipped.read_text(encoding="utf-8").split()[1] == "0.750000"


def test_curate_objects_preserves_multiple_boxes_for_multi_drone_image(tmp_path):
    import cv2
    import numpy as np

    curator = _load_curate_objects_script()
    source = tmp_path / "uploads"
    source.mkdir()
    ok = cv2.imwrite(str(source / "two-drone-upload-camera.jpg"), np.full((80, 120, 3), 180, dtype=np.uint8))
    assert ok

    summary = curator.add_target_named_uploads(
        source_dir=source,
        dataset_root=tmp_path / "dataset",
        max_per_class=4,
        val_ratio=0.0,
        augmentations=("flip",),
        bbox_provider=lambda path: [[0.25, 0.5, 0.2, 0.2], [0.7, 0.4, 0.3, 0.25]],
    )

    assert summary["added_images"] == 2
    original = tmp_path / "dataset" / "labels" / "train" / "two-drone-upload-camera.txt"
    flipped = tmp_path / "dataset" / "labels" / "train" / "two-drone-upload-camera__flip.txt"
    assert original.read_text(encoding="utf-8").splitlines() == [
        "1 0.250000 0.500000 0.200000 0.200000",
        "1 0.700000 0.400000 0.300000 0.250000",
    ]
    assert flipped.read_text(encoding="utf-8").splitlines() == [
        "1 0.750000 0.500000 0.200000 0.200000",
        "1 0.300000 0.400000 0.300000 0.250000",
    ]


def test_curate_objects_visual_augmentations_change_pixels_without_moving_box():
    import numpy as np

    curator = _load_curate_objects_script()
    gradient = np.arange(12 * 12, dtype=np.uint8).reshape(12, 12)
    image = np.dstack([gradient, np.flipud(gradient), np.fliplr(gradient)])
    bbox = [0.4, 0.5, 0.2, 0.3]

    for augmentation in ("contrast", "blur", "warm", "cool", "gray", "noise"):
        augmented, augmented_bbox = curator._augment(image, bbox, augmentation)
        assert augmented_bbox == bbox
        assert augmented.shape == image.shape
        assert not np.array_equal(augmented, image)


def test_source_audit_classifies_dataset_acquisition_paths(tmp_path):
    auditor = _load_source_audit_script()
    manifest = tmp_path / "dataset_sources.json"
    manifest.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "target_label": "drone",
                        "provider": "Hugging Face",
                        "url": "https://huggingface.co/datasets/example/drone-dataset",
                        "license_check_required": True,
                    },
                    {
                        "target_label": "fire_extinguisher",
                        "provider": "Roboflow Universe",
                        "url": "https://universe.roboflow.com/example/fire",
                        "license_check_required": True,
                    },
                    {
                        "target_label": "fire_extinguisher",
                        "provider": "Zenodo",
                        "url": "https://zenodo.org/records/13358169",
                        "license_check_required": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    report = auditor.audit_sources(manifest, check_network=False, env={})

    by_provider = {item["provider"]: item for item in report["sources"]}
    assert by_provider["Hugging Face"]["acquisition"] == "huggingface_dataset"
    assert by_provider["Hugging Face"]["requires_extra_dependency"] == "huggingface_hub"
    assert by_provider["Roboflow Universe"]["acquisition"] == "roboflow_export"
    assert by_provider["Roboflow Universe"]["requires_env"] == "ROBOFLOW_API_KEY"
    assert by_provider["Zenodo"]["acquisition"] == "zenodo_record"
    assert by_provider["Zenodo"]["record_id"] == "13358169"
    assert report["ready_for_automatic_download"] is False


def _load_train_faces_script():
    path = Path("yolo/scripts/train_faces.py")
    spec = importlib.util.spec_from_file_location("train_faces", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_validate_objects_script():
    path = Path("yolo/scripts/validate_objects.py")
    spec = importlib.util.spec_from_file_location("validate_objects", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_train_objects_script():
    path = Path("yolo/scripts/train_objects.py")
    spec = importlib.util.spec_from_file_location("train_objects", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_import_objects_script():
    path = Path("yolo/scripts/import_objects.py")
    spec = importlib.util.spec_from_file_location("import_objects", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_source_audit_script():
    path = Path("yolo/scripts/source_audit.py")
    spec = importlib.util.spec_from_file_location("source_audit", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_bootstrap_objects_script():
    path = Path("yolo/scripts/bootstrap_objects_from_uploads.py")
    spec = importlib.util.spec_from_file_location("bootstrap_objects_from_uploads", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_curate_objects_script():
    path = Path("yolo/scripts/curate_objects_dataset.py")
    spec = importlib.util.spec_from_file_location("curate_objects_dataset", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
