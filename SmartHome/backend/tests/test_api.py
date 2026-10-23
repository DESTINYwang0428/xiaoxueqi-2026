from io import BytesIO
import importlib.util
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient

from smart_home.app import create_app


def make_client(tmp_path):
    app = create_app(db_path=str(tmp_path / "test.db"), upload_dir=str(tmp_path / "uploads"), yolo_dir=str(tmp_path / "yolo"))
    return TestClient(app)


def test_hardware_status_updates_dashboard_and_history(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/hardware/status",
        json={
            "device_id": "arduino-uno-01",
            "temperature": 31.2,
            "light": "off",
            "light_brightness": 20,
            "door": "closed",
            "window": "open",
            "fan": "off",
            "timestamp": "2026-07-06 15:30:00",
        },
    )

    assert response.status_code == 200
    assert response.json()["offline"] is False

    dashboard = client.get("/api/dashboard/summary").json()
    assert dashboard["home_status"]["temperature"] == 31.2
    assert dashboard["home_status"]["window"] == "open"
    assert dashboard["devices"]["light"]["status"] == "off"

    history = client.get(
        "/api/history",
        params={
            "metric": "temperature",
            "from": "2026-07-06 00:00:00",
            "to": "2026-07-07 00:00:00",
        },
    ).json()
    assert history["metric"] == "temperature"
    assert any(point["value"] == 31.2 for point in history["points"])


def test_remote_command_lifecycle_tracks_pending_sent_and_acked(tmp_path):
    client = make_client(tmp_path)

    command = client.post(
        "/api/devices/light/commands",
        json={"device": "light", "action": "on", "value": 80, "reason": "remote_control"},
    ).json()

    assert command["status"] == "pending"
    command_id = command["command_id"]

    pulled = client.get("/api/hardware/commands", params={"device_id": "arduino-uno-01"}).json()
    assert pulled[0]["command_id"] == command_id
    assert pulled[0]["status"] == "sent"

    ack = client.post(
        "/api/hardware/ack",
        json={"command_id": command_id, "status": "acked", "message": "light turned on"},
    ).json()
    assert ack["status"] == "acked"

    devices = client.get("/api/devices").json()
    assert devices["devices"]["light"]["status"] == "on"
    assert devices["devices"]["light"]["brightness"] == 80


def test_devices_are_grouped_by_room_and_can_be_added_deleted(tmp_path):
    client = make_client(tmp_path)

    all_devices = client.get("/api/devices").json()["devices"]
    assert len([item for item in all_devices.values() if item["room"] == "客厅"]) == 6
    assert len([item for item in all_devices.values() if item["room"] == "卧室"]) == 4
    assert len([item for item in all_devices.values() if item["room"] == "厨房"]) == 4

    added = client.post(
        "/api/devices",
        json={"name": "卧室空调", "type": "ac", "room": "卧室", "status": "off", "power_watts": 760},
    )

    assert added.status_code == 200
    device = added.json()["device"]
    assert device["room"] == "卧室"
    bedroom = client.get("/api/devices", params={"room": "卧室"}).json()["devices"]
    assert device["id"] in bedroom

    deleted = client.delete(f"/api/devices/{device['id']}")
    assert deleted.status_code == 200
    bedroom_after = client.get("/api/devices", params={"room": "卧室"}).json()["devices"]
    assert device["id"] not in bedroom_after


def test_bulb_detection_creates_light_command_and_event(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/hardware/image",
        data={"device_id": "arduino-uno-01", "camera_id": "living-room-camera"},
        files={"image": ("bulb-demo.jpg", BytesIO(b"demo image bytes"), "image/jpeg")},
    )

    assert response.status_code == 200
    body = response.json()
    labels = [item["label"] for item in body["recognitions"]]
    assert "light_bulb" in labels
    assert body["automation_triggered"] is True

    commands = client.get("/api/hardware/commands", params={"device_id": "arduino-uno-01"}).json()
    assert any(command["device"] == "light" and command["action"] == "on" for command in commands)

    events = client.get("/api/events").json()["events"]
    assert any("检测到灯泡" in event["title"] for event in events)


def test_yolo_ready_capabilities_and_camera_sources_are_exposed(tmp_path):
    client = make_client(tmp_path)

    capabilities = client.get("/api/recognition/capabilities").json()

    assert capabilities["recognition_mode"] == "demo_with_yolo_ready_interfaces"
    assert capabilities["object_detection"]["model_family"] == "YOLO"
    assert capabilities["object_detection"]["labels"] == [
        "person",
        "drone",
        "fire_extinguisher",
        "fire_hydrant",
        "light_bulb",
    ]
    assert capabilities["face_recognition"]["enroll_endpoint"] == "/api/recognition/faces/enroll"
    assert capabilities["face_recognition"]["identify_endpoint"] == "/api/recognition/faces/identify"

    sources = client.get("/api/cameras/sources").json()
    source_ids = [source["id"] for source in sources["sources"]]
    assert "local-browser-camera" in source_ids
    assert "arduino-camera-upload" in source_ids
    assert sources["arduino"]["board"] == "Arduino Uno R3"
    assert "温湿度传感器" in sources["arduino"]["modules"]


def test_face_enrollment_and_image_identification_interfaces(tmp_path):
    client = make_client(tmp_path)

    enrolled = client.post(
        "/api/recognition/faces/enroll",
        data={
            "name": "王同学",
            "role": "组员",
            "authorized": "true",
            "face_token": "wang",
            "camera_id": "door-camera",
        },
        files={"image": ("wang-face.jpg", BytesIO(b"face bytes"), "image/jpeg")},
    )

    assert enrolled.status_code == 200
    member = enrolled.json()["member"]
    assert member["name"] == "王同学"
    assert member["authorized"] is True
    assert enrolled.json()["next_step"] == "train_or_refresh_face_embeddings"
    training_sample_path = enrolled.json()["training_sample_path"]
    assert "datasets/faces/raw/wang" in training_sample_path.replace("\\", "/")
    assert (tmp_path / "yolo" / "datasets" / "faces" / "raw" / "wang").exists()

    identified = client.post(
        "/api/recognition/faces/identify",
        data={"camera_id": "door-camera", "face_token": "wang"},
        files={"image": ("door-camera-wang.jpg", BytesIO(b"face bytes"), "image/jpeg")},
    ).json()

    assert identified["authorized"] is True
    assert identified["member"]["name"] == "王同学"
    assert identified["match"]["label"] == "王同学"
    assert identified["recognition_mode"] == "demo_with_yolo_ready_interfaces"

    commands = client.get("/api/hardware/commands", params={"device_id": "arduino-uno-01"}).json()
    assert any(command["device"] == "door" and command["action"] == "open" for command in commands)


def test_resident_enrollment_persists_photo_and_contact_profile(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/recognition/faces/enroll",
        data={
            "name": "王同学",
            "role": "住户",
            "gender": "女",
            "phone": "13800138000",
            "authorized": "true",
            "face_token": "wang-profile",
            "camera_id": "resident-enroll",
        },
        files={"image": ("wang-profile.jpg", BytesIO(b"profile face bytes"), "image/jpeg")},
    )

    assert response.status_code == 200
    member = response.json()["member"]
    assert member["name"] == "王同学"
    assert member["gender"] == "女"
    assert member["phone"] == "13800138000"
    assert member["photo_path"]
    assert member["photo_url"].startswith("/uploads/")
    assert (tmp_path / "uploads" / Path(member["photo_path"]).name).exists()

    members = client.get("/api/members").json()["members"]
    saved = next(item for item in members if item["face_token"] == "wang-profile")
    assert saved["gender"] == "女"
    assert saved["phone"] == "13800138000"
    assert saved["photo_url"] == member["photo_url"]


def test_member_management_can_delete_resident(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/recognition/faces/enroll",
        data={
            "name": "王同学",
            "role": "住户",
            "gender": "女",
            "phone": "13800138000",
            "authorized": "true",
            "face_token": "wang-delete",
            "camera_id": "resident-enroll",
        },
        files={"image": ("wang-profile.jpg", BytesIO(b"profile face bytes"), "image/jpeg")},
    )
    member_id = response.json()["member"]["id"]

    deleted = client.delete(f"/api/members/{member_id}")

    assert deleted.status_code == 200
    members = client.get("/api/members").json()["members"]
    assert all(member["id"] != member_id for member in members)


def test_auth_register_login_and_profile_avatar_update(tmp_path):
    client = make_client(tmp_path)

    registered = client.post(
        "/api/auth/register",
        json={"username": "anan", "password": "123456", "display_name": "安", "phone": "13800138000"},
    )

    assert registered.status_code == 200
    user = registered.json()["user"]
    assert user["username"] == "anan"
    assert "password_hash" not in user

    logged_in = client.post("/api/auth/login", json={"username": "anan", "password": "123456"})
    assert logged_in.status_code == 200
    assert logged_in.json()["user"]["id"] == user["id"]

    updated = client.post(
        "/api/profile",
        data={"user_id": user["id"], "display_name": "安同学", "phone": "13900000001"},
        files={"avatar": ("avatar.jpg", BytesIO(b"avatar bytes"), "image/jpeg")},
    )

    assert updated.status_code == 200
    profile = updated.json()["user"]
    assert profile["display_name"] == "安同学"
    assert profile["phone"] == "13900000001"
    assert profile["avatar_url"].startswith("/uploads/")


def test_face_identification_can_match_uploaded_image_without_token(tmp_path):
    yolo_dir = tmp_path / "yolo"
    raw_dir = yolo_dir / "datasets" / "faces" / "raw"
    (raw_dir / "zhang").mkdir(parents=True)
    (raw_dir / "zhang" / "sample-a.jpg").write_bytes(b"same-zhang-face")
    train_faces = _load_train_faces_script()
    train_faces.build_face_artifacts(raw_dir, yolo_dir / "runs" / "faces" / "face_manifest.json", yolo_dir / "runs" / "faces" / "embeddings.json")

    app = create_app(db_path=str(tmp_path / "test.db"), upload_dir=str(tmp_path / "uploads"), yolo_dir=str(yolo_dir))
    client = TestClient(app)

    identified = client.post(
        "/api/recognition/faces/identify",
        data={"camera_id": "door-camera"},
        files={"image": ("door-camera.jpg", BytesIO(b"same-zhang-face"), "image/jpeg")},
    ).json()

    assert identified["authorized"] is True
    assert identified["member"]["name"] == "张同学"
    assert identified["match"]["face_token"] == "zhang"
    assert identified["match"]["confidence"] >= 0.9


def test_yolo_workspace_status_reports_training_readiness(tmp_path):
    client = make_client(tmp_path)

    (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "images" / "train").mkdir(parents=True, exist_ok=True)
    (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "labels" / "train").mkdir(parents=True, exist_ok=True)
    (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "images" / "train" / "drone-001.jpg").write_bytes(b"jpg")
    (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "labels" / "train" / "drone-001.txt").write_text("1 0.5 0.5 0.2 0.2", encoding="utf-8")

    client.post(
        "/api/recognition/faces/enroll",
        data={"name": "王同学", "authorized": "true", "face_token": "wang"},
        files={"image": ("wang-face.jpg", BytesIO(b"face bytes"), "image/jpeg")},
    )

    status = client.get("/api/yolo/workspace/status").json()

    assert status["root"].replace("\\", "/").endswith("/yolo")
    assert status["object_detection"]["labels"] == ["person", "drone", "fire_extinguisher", "fire_hydrant", "light_bulb"]
    assert status["object_detection"]["dataset"]["train"]["images"] == 1
    assert status["object_detection"]["dataset"]["train"]["labels"] == 1
    assert status["object_detection"]["dataset"]["ready_for_training"] is False
    assert "train:fire_extinguisher" in status["object_detection"]["dataset"]["missing_required_coverage"]
    assert status["object_detection"]["weights"]["path"].replace("\\", "/").endswith("xiaofangshuanAndMiehuoqi/train-4/weights/best.pt")
    assert status["object_detection"]["ready_for_real_inference"] is False
    assert status["face_recognition"]["raw_samples"]["wang"] == 1
    assert status["arduino"]["image_upload_endpoint"] == "/api/hardware/image"


def _load_train_faces_script():
    path = Path("yolo/scripts/train_faces.py")
    spec = importlib.util.spec_from_file_location("train_faces", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_yolo_object_dataset_sample_upload_preserves_label_contract(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/yolo/datasets/object-samples",
        data={"label": "drone", "split": "train", "yolo_label": "1 0.5 0.5 0.2 0.2"},
        files={"image": ("yard-drone.jpg", BytesIO(b"drone image"), "image/jpeg")},
    )

    assert response.status_code == 200
    sample = response.json()["sample"]
    assert sample["label"] == "drone"
    assert sample["class_index"] == 1
    assert sample["image_path"].replace("\\", "/").endswith("/images/train/yard-drone.jpg")
    assert sample["label_path"].replace("\\", "/").endswith("/labels/train/yard-drone.txt")
    assert (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "images" / "train" / "yard-drone.jpg").exists()
    assert (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "labels" / "train" / "yard-drone.txt").read_text(encoding="utf-8") == "1 0.5 0.5 0.2 0.2\n"

    rejected = client.post(
        "/api/yolo/datasets/object-samples",
        data={"label": "car", "split": "train"},
        files={"image": ("car.jpg", BytesIO(b"car image"), "image/jpeg")},
    )
    assert rejected.status_code == 400


def test_yolo_object_sample_upload_accepts_bbox_from_gui_collection(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/yolo/datasets/object-samples",
        data={"label": "fire_extinguisher", "split": "val", "bbox": "0.25,0.3,0.4,0.5"},
        files={"image": ("hall-extinguisher.jpg", BytesIO(b"extinguisher image"), "image/jpeg")},
    )

    assert response.status_code == 200
    sample = response.json()["sample"]
    assert sample["class_index"] == 2
    assert sample["needs_annotation"] is False
    assert sample["label_path"].replace("\\", "/").endswith("/labels/val/hall-extinguisher.txt")
    label_text = (tmp_path / "yolo" / "datasets" / "smart-home-objects" / "labels" / "val" / "hall-extinguisher.txt").read_text(encoding="utf-8")
    assert label_text == "2 0.450000 0.550000 0.400000 0.500000\n"


def test_yolo_dataset_sources_are_exposed_to_frontend_and_docs(tmp_path):
    client = make_client(tmp_path)

    response = client.get("/api/yolo/dataset-sources")

    assert response.status_code == 200
    sources = response.json()["sources"]
    labels = {source["target_label"] for source in sources}
    assert {"drone", "fire_extinguisher"} <= labels
    assert all(source["license_check_required"] is True for source in sources)


def test_drone_and_extinguisher_detection_are_supported_labels(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/hardware/image",
        data={"device_id": "arduino-uno-01", "camera_id": "yard-camera"},
        files={"image": ("drone-fire-extinguisher-demo.jpg", BytesIO(b"demo image bytes"), "image/jpeg")},
    )

    assert response.status_code == 200
    body = response.json()
    labels = [item["label"] for item in body["recognitions"]]
    assert "drone" in labels
    assert "fire_extinguisher" in labels
    assert body["recognition_mode"] == "demo_with_yolo_ready_interfaces"


def test_analyze_image_target_upload_records_recognition_results(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/recognition/analyze-image",
        data={"camera_id": "fire-hydrant-upload-camera", "target": "fire_hydrant"},
        files={"image": ("manual-fire-extinguisher-demo.jpg", BytesIO(b"demo image bytes"), "image/jpeg")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["target"] == "fire_hydrant"
    labels = [item["label"] for item in body["recognitions"]]
    assert "fire_extinguisher" in labels

    with sqlite3.connect(tmp_path / "test.db") as conn:
        stored_labels = [row[0] for row in conn.execute("SELECT label FROM recognition_results")]
    assert "fire_extinguisher" in stored_labels


def test_face_access_allows_two_authorized_members_and_rejects_guest(tmp_path):
    client = make_client(tmp_path)

    allowed_a = client.post("/api/recognition/face", json={"face_token": "zhang", "camera_id": "door"}).json()
    allowed_b = client.post("/api/recognition/face", json={"face_token": "li", "camera_id": "door"}).json()
    rejected = client.post("/api/recognition/face", json={"face_token": "stranger", "camera_id": "door"}).json()

    assert allowed_a["authorized"] is True
    assert allowed_b["authorized"] is True
    assert rejected["authorized"] is False

    commands = client.get("/api/hardware/commands", params={"device_id": "arduino-uno-01"}).json()
    assert any(command["device"] == "door" and command["action"] == "open" for command in commands)

    events = client.get("/api/events").json()["events"]
    assert any(event["severity"] == "warning" and "未授权" in event["title"] for event in events)


def test_automation_rule_can_be_disabled(tmp_path):
    client = make_client(tmp_path)

    client.post("/api/automation/rules/bulb-turns-light-on/toggle", json={"enabled": False})
    response = client.post(
        "/api/hardware/image",
        data={"device_id": "arduino-uno-01", "camera_id": "living-room-camera"},
        files={"image": ("bulb-demo.jpg", BytesIO(b"demo image bytes"), "image/jpeg")},
    ).json()

    assert response["automation_triggered"] is False


def test_history_uses_public_from_query_parameter(tmp_path):
    client = make_client(tmp_path)
    client.post(
        "/api/hardware/status",
        json={
            "device_id": "arduino-uno-01",
            "temperature": 29.0,
            "light": "on",
            "light_brightness": 50,
            "door": "closed",
            "window": "closed",
            "fan": "off",
            "timestamp": "2026-07-06 15:30:00",
        },
    )

    history = client.get(
        "/api/history",
        params={
            "metric": "temperature",
            "from": "2035-07-07 00:00:00",
            "to": "2035-07-08 00:00:00",
        },
    ).json()

    assert history["points"] == []


def test_stats_summary_changes_with_range(tmp_path):
    client = make_client(tmp_path)

    day = client.get("/api/stats/summary", params={"range": "day"}).json()
    week = client.get("/api/stats/summary", params={"range": "week"}).json()
    month = client.get("/api/stats/summary", params={"range": "month"}).json()

    assert day["range"] == "day"
    assert week["range"] == "week"
    assert month["range"] == "month"
    assert week["energy_today_kwh"] != day["energy_today_kwh"]
    assert month["energy_today_kwh"] > week["energy_today_kwh"]
    assert week["energy_points"][0]["label"] == "一"

def test_stats_summary_does_not_fallback_to_today_for_cross_range_dates(tmp_path):
    client = make_client(tmp_path)

    day_from_week = client.get("/api/stats/summary", params={"range": "day", "date": "2028-W28"}).json()
    month_from_week = client.get("/api/stats/summary", params={"range": "month", "date": "2028-W28"}).json()
    future_day = client.get("/api/stats/summary", params={"range": "day", "date": "2028-07-07"}).json()

    assert day_from_week["selected_date"] == "2028-07-10"
    assert month_from_week["selected_date"] == "2028-07"
    assert day_from_week["energy_today_kwh"] == 0
    assert month_from_week["energy_today_kwh"] == 0
    assert future_day["selected_date"] == "2028-07-07"
    assert future_day["energy_today_kwh"] == 0
