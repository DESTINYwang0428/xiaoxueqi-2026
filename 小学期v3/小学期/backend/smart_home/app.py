from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .database import DEFAULT_ACCOUNT_ID, DEFAULT_HARDWARE_ID, SmartHomeRepository
from .recognition import DEFAULT_OBJECT_WEIGHTS_PATH, DemoRecognitionEngine
from .yolo_workspace import YoloWorkspace


class HardwareStatus(BaseModel):
    device_id: str
    temperature: float
    light: str
    light_brightness: int = Field(ge=0, le=100)
    door: str
    window: str
    fan: str
    timestamp: str | None = None


class DeviceCommandIn(BaseModel):
    device: str
    action: str
    value: int | None = Field(default=None, ge=0, le=100)
    reason: str = "remote_control"


class CommandAck(BaseModel):
    command_id: str
    status: str
    message: str = ""


class FaceRecognitionIn(BaseModel):
    face_token: str
    camera_id: str = "door-camera"


class MemberIn(BaseModel):
    name: str
    role: str = "成员"
    authorized: bool = True
    face_token: str
    avatar: str | None = None
    color: str = "#7c4dff"
    gender: str = ""
    phone: str = ""
    photo_path: str = ""


class DeviceIn(BaseModel):
    name: str
    type: str
    room: str
    status: str = "off"
    brightness: int | None = Field(default=None, ge=0, le=100)
    power_watts: float = 0


class RegisterIn(BaseModel):
    username: str
    password: str
    display_name: str
    phone: str = ""


class LoginIn(BaseModel):
    username: str
    password: str


class ToggleRuleIn(BaseModel):
    enabled: bool


def _account_id(header_value: str | None = None) -> str:
    return (header_value or DEFAULT_ACCOUNT_ID).strip()


def _scoped_face_token(user_id: str, face_token: str) -> str:
    return face_token if user_id == DEFAULT_ACCOUNT_ID else f"{user_id}__{face_token}"


def _unscoped_face_token(user_id: str, face_token: str) -> str:
    prefix = f"{user_id}__"
    return face_token.removeprefix(prefix) if user_id and face_token.startswith(prefix) else face_token


def create_app(
    db_path: str = "backend/data/smart_home.db",
    upload_dir: str = "backend/uploads",
    yolo_dir: str = "yolo",
) -> FastAPI:
    repo = SmartHomeRepository(db_path)
    yolo_workspace = YoloWorkspace(yolo_dir)
    recognition = DemoRecognitionEngine(yolo_workspace.object_weights, yolo_workspace.face_embeddings)
    uploads = Path(upload_dir)
    uploads.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="Smart Home Control Platform", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.repo = repo
    app.mount("/uploads", StaticFiles(directory=str(uploads)), name="uploads")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "recognition_mode": recognition.recognition_mode}

    @app.get("/api/recognition/capabilities")
    def recognition_capabilities() -> dict[str, object]:
        return recognition.capabilities()

    @app.get("/api/cameras/sources")
    def camera_sources() -> dict[str, object]:
        return _camera_sources_payload()

    @app.get("/api/yolo/workspace/status")
    def yolo_workspace_status() -> dict[str, object]:
        return yolo_workspace.status()

    @app.get("/api/yolo/dataset-sources")
    def yolo_dataset_sources() -> dict[str, object]:
        return {"sources": yolo_workspace.dataset_sources()}

    @app.post("/api/yolo/datasets/object-samples")
    async def add_yolo_object_sample(
        label: Annotated[str, Form()],
        image: Annotated[UploadFile, File()],
        split: Annotated[str, Form()] = "train",
        yolo_label: Annotated[str | None, Form()] = None,
        bbox: Annotated[str | None, Form()] = None,
    ) -> dict[str, object]:
        image_path = await _save_upload(uploads, image)
        try:
            label_line = yolo_label or _bbox_to_yolo_label(label, bbox)
            sample = yolo_workspace.save_object_sample(label, split, image_path, image.filename or "sample.jpg", label_line)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"sample": sample, "workspace": yolo_workspace.status()["object_detection"]["dataset"]}

    @app.post("/api/hardware/status")
    def hardware_status(
        payload: HardwareStatus,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        latest = repo.add_status(payload.model_dump(), user_id)
        automation_events = []
        if payload.temperature > 30 and repo.is_rule_enabled("hot-room-turns-fan-on"):
            command = repo.create_command(str(uuid.uuid4()), "fan", "on", None, "automation:temperature", user_id=user_id)
            event = repo.add_event(
                str(uuid.uuid4()),
                "automation",
                "温度过高，自动开启风扇",
                f"当前温度 {payload.temperature:.1f}°C，已生成风扇开启命令。",
                "warning",
                "automation",
                user_id,
            )
            automation_events.append({"command": command, "event": event})
        return {"ok": True, "offline": False, "latest": latest, "automation_events": automation_events}

    def record_image_recognition(
        device_id: str,
        camera_id: str,
        image_path: str,
        user_id: str,
        target: str | None = None,
    ) -> dict[str, object]:
        detections = recognition.detect_objects(image_path, target=target)
        recognitions = []
        automation_triggered = False

        for detection in detections:
            result = repo.add_recognition(
                str(uuid.uuid4()),
                "object",
                str(detection["label"]),
                float(detection["confidence"]),
                camera_id,
                image_path,
                {"device_id": device_id, "engine": recognition.recognition_mode, "target": target},
                user_id,
            )
            recognitions.append(result)

        if any(item["label"] == "light_bulb" for item in recognitions):
            repo.add_event(
                str(uuid.uuid4()),
                "recognition",
                "检测到灯泡",
                "摄像头识别到灯泡目标，可触发智能开灯场景。",
                "info",
                "recognition",
                user_id,
            )
            if repo.is_rule_enabled("bulb-turns-light-on"):
                repo.create_command(str(uuid.uuid4()), "light", "on", 100, "automation:light_bulb", user_id=user_id)
                automation_triggered = True

        if any(item["label"] == "drone" for item in recognitions):
            repo.add_event(
                str(uuid.uuid4()),
                "recognition",
                "识别到无人机",
                f"摄像头 {camera_id} 检测到无人机目标，已记录安防事件。",
                "warning",
                "recognition",
                user_id,
            )

        if any(item["label"] in {"fire_extinguisher", "fire_hydrant"} for item in recognitions):
            repo.add_event(
                str(uuid.uuid4()),
                "recognition",
                "灭火器巡检正常",
                f"摄像头 {camera_id} 检测到灭火器目标，可用于消防物资巡检。",
                "success",
                "recognition",
                user_id,
            )

        payload = {
            "ok": True,
            "recognition_mode": recognition.recognition_mode,
            "image_path": image_path,
            "recognitions": recognitions,
            "automation_triggered": automation_triggered,
        }
        if target:
            payload["target"] = target
        return payload

    @app.post("/api/hardware/image")
    async def hardware_image(
        device_id: Annotated[str, Form()],
        camera_id: Annotated[str, Form()],
        image: Annotated[UploadFile, File()],
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        image_path = await _save_upload(uploads, image)
        return record_image_recognition(device_id, camera_id, image_path, user_id)

    @app.get("/api/hardware/commands")
    def hardware_commands(device_id: str = DEFAULT_HARDWARE_ID) -> list[dict[str, object]]:
        return repo.fetch_pending_commands(device_id)

    @app.post("/api/hardware/ack")
    def hardware_ack(payload: CommandAck) -> dict[str, object]:
        try:
            return repo.ack_command(payload.command_id, payload.status, payload.message)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="command not found") from exc

    @app.get("/api/dashboard/summary")
    def dashboard_summary(x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        latest = repo.latest_status(user_id)
        devices = repo.list_devices(user_id)
        return {
            "recognition_mode": recognition.recognition_mode,
            "home_status": {
                "temperature": latest.get("temperature", 26.5),
                "light": latest.get("light", devices["light"]["status"]),
                "light_brightness": latest.get("light_brightness", devices["light"]["brightness"]),
                "door": latest.get("door", devices["door"]["status"]),
                "window": latest.get("window", devices["window"]["status"]),
                "fan": latest.get("fan", devices["fan"]["status"]),
                "air_quality": "良好",
                "offline": False,
            },
            "devices": devices,
            "members": repo.list_members(user_id),
            "events": repo.list_events(8, user_id),
            "automation_rules": repo.list_rules(),
        }

    @app.get("/api/devices")
    def devices(
        room: str | None = None,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        all_devices = repo.list_devices(user_id)
        if room:
            all_devices = {device_id: device for device_id, device in all_devices.items() if device["room"] == room}
        return {"devices": all_devices}

    @app.post("/api/devices")
    def add_device(
        payload: DeviceIn,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        device_id = f"{payload.room}-{payload.type}-{uuid.uuid4().hex[:6]}"
        device = repo.add_device({"id": device_id, **payload.model_dump()}, user_id)
        return {"device": device}

    @app.delete("/api/devices/{device_id}")
    def delete_device(
        device_id: str,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        if not repo.delete_device(device_id, user_id):
            raise HTTPException(status_code=404, detail="device not found")
        return {"ok": True, "device_id": device_id}

    @app.post("/api/devices/{device_id}/commands")
    def create_device_command(
        device_id: str,
        payload: DeviceCommandIn,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        device = payload.device or device_id
        return repo.create_command(str(uuid.uuid4()), device, payload.action, payload.value, payload.reason, user_id=user_id)

    @app.get("/api/events")
    def events(limit: int = 50, x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None) -> dict[str, object]:
        return {"events": repo.list_events(limit, _account_id(x_user_id))}

    @app.get("/api/history")
    def history(
        metric: str,
        from_: str | None = Query(default=None, alias="from"),
        to: str | None = None,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        try:
            points = repo.history(metric, from_, to, _account_id(x_user_id))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="unsupported metric") from exc
        return {"metric": metric, "points": points}

    @app.get("/api/members")
    def members(x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None) -> dict[str, object]:
        return {"members": repo.list_members(_account_id(x_user_id))}

    @app.post("/api/members")
    def add_member(
        payload: MemberIn,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        member_id = f"member-{uuid.uuid4().hex[:8]}"
        try:
            member = repo.add_member({"id": member_id, **payload.model_dump()}, _account_id(x_user_id))
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"member": member}

    @app.delete("/api/members/{member_id}")
    def delete_member(member_id: str, x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None) -> dict[str, object]:
        if not repo.delete_member(member_id, _account_id(x_user_id)):
            raise HTTPException(status_code=404, detail="member not found")
        return {"ok": True, "member_id": member_id}

    @app.post("/api/auth/register")
    def register(payload: RegisterIn) -> dict[str, object]:
        try:
            user = repo.register_user(payload.username, payload.password, payload.display_name, payload.phone)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"user": user}

    @app.post("/api/auth/login")
    def login(payload: LoginIn) -> dict[str, object]:
        user = repo.login_user(payload.username, payload.password)
        if user is None:
            raise HTTPException(status_code=401, detail="invalid username or password")
        return {"user": user}

    @app.post("/api/profile")
    async def update_profile(
        user_id: Annotated[str, Form()],
        display_name: Annotated[str | None, Form()] = None,
        phone: Annotated[str | None, Form()] = None,
        avatar: Annotated[UploadFile | None, File()] = None,
    ) -> dict[str, object]:
        avatar_path = await _save_upload(uploads, avatar) if avatar else None
        user = repo.update_user_profile(user_id, display_name, phone, avatar_path)
        if user is None:
            raise HTTPException(status_code=404, detail="user not found")
        return {"user": user}

    @app.post("/api/recognition/faces/enroll")
    async def enroll_face(
        name: Annotated[str, Form()],
        role: Annotated[str, Form()] = "成员",
        gender: Annotated[str, Form()] = "",
        phone: Annotated[str, Form()] = "",
        authorized: Annotated[bool, Form()] = True,
        face_token: Annotated[str | None, Form()] = None,
        camera_id: Annotated[str, Form()] = "door-camera",
        image: Annotated[UploadFile | None, File()] = None,
        images: Annotated[list[UploadFile] | None, File()] = None,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        face_images = list(images or [])
        if image is not None:
            face_images.append(image)
        if len(face_images) < 5:
            raise HTTPException(status_code=400, detail="at least 5 resident face photos are required")

        token = face_token or f"face-{uuid.uuid4().hex[:8]}"
        image_paths = [await _save_upload(uploads, item) for item in face_images]
        image_path = image_paths[0] if image_paths else None
        training_sample_paths = [yolo_workspace.save_face_sample(_scoped_face_token(user_id, token), path) for path in image_paths]
        training_sample_path = training_sample_paths[0] if training_sample_paths else None
        embedding_model_refreshed = False
        if training_sample_paths:
            embedding_model_refreshed = yolo_workspace.refresh_face_embeddings()
            if embedding_model_refreshed:
                recognition.reload_face_embeddings()
        try:
            member = repo.add_member(
                {
                    "id": f"member-{uuid.uuid4().hex[:8]}",
                    "name": name,
                    "role": role,
                    "gender": gender,
                    "phone": phone,
                    "authorized": authorized,
                    "face_token": token,
                    "avatar": name[:1] or "访",
                    "color": "#7c4dff",
                    "photo_path": image_path or "",
                },
                user_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        repo.add_recognition(
            str(uuid.uuid4()),
            "face_enrollment",
            member["name"],
            1.0,
            camera_id,
            image_path,
            {
                "face_token": token,
                "engine": recognition.recognition_mode,
                "pipeline": "insightface_arcface",
                "sample_count": len(training_sample_paths),
            },
            user_id,
        )
        repo.add_event(
            str(uuid.uuid4()),
            "access",
            "录入人脸",
            f"{member['name']} 已加入人脸识别白名单。",
            "success" if member["authorized"] else "info",
            "recognition",
            user_id,
        )
        return {
            "member": member,
            "image_path": image_path,
            "training_sample_path": training_sample_path,
            "training_sample_paths": training_sample_paths,
            "embedding_model_refreshed": embedding_model_refreshed,
            "recognition_mode": recognition.recognition_mode,
            "next_step": "train_or_refresh_face_embeddings",
        }

    @app.post("/api/recognition/faces/identify")
    async def identify_face(
        camera_id: Annotated[str, Form()] = "door-camera",
        face_token: Annotated[str | None, Form()] = None,
        image: Annotated[UploadFile | None, File()] = None,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        if image is None:
            raise HTTPException(status_code=400, detail="image is required")

        image_path = await _save_upload(uploads, image)
        match = recognition.identify_face_token(image_path, face_token)
        token = _unscoped_face_token(user_id, str(match["face_token"]))
        confidence = float(match["confidence"])
        reason = str(match.get("reason", "matched" if token != "stranger" else "unknown"))
        member = repo.find_member_by_face(token, user_id)
        if (not member or not member["authorized"]) and reason == "ambiguous_match":
            resolved = _resolve_ambiguous_member(match, repo, user_id)
            if resolved is not None:
                member, token, confidence = resolved
                reason = "ambiguous_resolved"
        authorized = bool(member and member["authorized"])

        repo.add_recognition(
            str(uuid.uuid4()),
            "face",
            member["name"] if member else "unknown",
            confidence,
            camera_id,
            image_path,
            {
                "face_token": token,
                "engine": recognition.recognition_mode,
                "pipeline": "insightface_arcface_embedding",
                "reason": reason,
                "candidate": match.get("candidate"),
            },
            user_id,
        )

        if authorized:
            repo.add_event(
                str(uuid.uuid4()),
                "access",
                "人脸识别成功",
                f"{member['name']} 认证通过，入户门开启。",
                "success",
                "recognition",
                user_id,
            )
            if repo.is_rule_enabled("face-opens-door"):
                repo.create_command(str(uuid.uuid4()), "door", "open", None, "automation:face_authorized", user_id=user_id)
            return {
                "authorized": True,
                "member": member,
                "image_path": image_path,
                "recognition_mode": recognition.recognition_mode,
                "match": {"label": member["name"], "confidence": confidence, "face_token": token, "reason": reason},
            }

        repo.add_event(
            str(uuid.uuid4()),
            "security",
            "未授权人员尝试进入",
            f"摄像头 {camera_id} 捕获到未授权人员。",
            "warning",
            "recognition",
            user_id,
        )
        return {
            "authorized": False,
            "member": None,
            "image_path": image_path,
            "recognition_mode": recognition.recognition_mode,
            "match": {"label": "unknown", "confidence": confidence, "face_token": token, "reason": reason},
        }

    @app.post("/api/recognition/face")
    def face_recognition(
        payload: FaceRecognitionIn,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        member = repo.find_member_by_face(payload.face_token, user_id) or _demo_face_member(payload.face_token)
        authorized = bool(member and member["authorized"])

        if authorized:
            repo.add_recognition(
                str(uuid.uuid4()),
                "face",
                member["name"],
                0.96,
                payload.camera_id,
                None,
                {"face_token": payload.face_token, "engine": recognition.recognition_mode},
                user_id,
            )
            repo.add_event(
                str(uuid.uuid4()),
                "access",
                "人脸识别成功",
                f"{member['name']} 认证通过，入户门开启。",
                "success",
                "recognition",
                user_id,
            )
            if repo.is_rule_enabled("face-opens-door"):
                repo.create_command(str(uuid.uuid4()), "door", "open", None, "automation:face_authorized", user_id=user_id)
            return {"authorized": True, "member": member, "recognition_mode": recognition.recognition_mode}

        repo.add_event(
            str(uuid.uuid4()),
            "security",
            "未授权人员尝试进入",
            f"摄像头 {payload.camera_id} 捕获到未授权 face_token={payload.face_token}。",
            "warning",
            "recognition",
            user_id,
        )
        return {"authorized": False, "member": None, "recognition_mode": recognition.recognition_mode}

    @app.post("/api/recognition/analyze-image")
    async def analyze_image(
        camera_id: Annotated[str, Form()] = "manual-upload",
        target: Annotated[str | None, Form()] = None,
        image: Annotated[UploadFile | None, File()] = None,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        if image is None:
            raise HTTPException(status_code=400, detail="image is required")
        user_id = _account_id(x_user_id)
        image_path = await _save_upload(uploads, image)
        return record_image_recognition(DEFAULT_HARDWARE_ID, camera_id, image_path, user_id, target)

    @app.post("/api/automation/rules/{rule_id}/toggle")
    def toggle_rule(rule_id: str, payload: ToggleRuleIn) -> dict[str, object]:
        try:
            return {"rule": repo.toggle_rule(rule_id, payload.enabled)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="rule not found") from exc

    @app.get("/api/stats/summary")
    def stats_summary(
        range: str = "day",
        date: str | None = None,
        x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    ) -> dict[str, object]:
        user_id = _account_id(x_user_id)
        devices = repo.list_devices(user_id)
        normalized_range, selected_date, start, end = _stats_period(range, date)
        logs = repo.status_logs_between(_dt_text(start), _dt_text(end), user_id)
        energy, temperature_points = _stats_points(normalized_range, start, end, logs, devices)
        usage = _stats_usage(logs, devices)
        energy_today_kwh = round(sum(point["value"] for point in energy), 1)
        return {
            "range": normalized_range,
            "selected_date": selected_date,
            "energy_today_kwh": energy_today_kwh,
            "energy_points": energy,
            "temperature_points": temperature_points,
            "usage": usage,
        }

    return app


def _stats_period(range_name: str, selected: str | None) -> tuple[str, str, datetime, datetime]:
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    range_name = range_name if range_name in {"day", "week", "month"} else "day"

    if range_name == "week":
        selected_text = _coerce_week_value(selected, today)
        start = _week_start(selected_text)
        return "week", selected_text, start, start + timedelta(days=7)

    if range_name == "month":
        selected_text = _coerce_month_value(selected, today)
        start = datetime.strptime(selected_text, "%Y-%m")
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        return "month", selected_text, start, next_month

    selected_text = _coerce_day_value(selected, today)
    start = datetime.strptime(selected_text, "%Y-%m-%d")
    return "day", selected_text, start, start + timedelta(days=1)


def _coerce_day_value(selected: str | None, fallback: datetime) -> str:
    day = _normalize_day_value(selected)
    if day:
        return day

    week = _normalize_week_value(selected)
    if week:
        return _week_start(week).strftime("%Y-%m-%d")

    month = _normalize_month_value(selected)
    if month:
        return f"{month}-01"

    return fallback.strftime("%Y-%m-%d")


def _coerce_week_value(selected: str | None, fallback: datetime) -> str:
    week = _normalize_week_value(selected)
    if week:
        return week

    day = _normalize_day_value(selected)
    if day:
        return _week_value(datetime.strptime(day, "%Y-%m-%d"))

    month = _normalize_month_value(selected)
    if month:
        return _week_value(datetime.strptime(month, "%Y-%m"))

    return _week_value(fallback)


def _coerce_month_value(selected: str | None, fallback: datetime) -> str:
    month = _normalize_month_value(selected)
    if month:
        return month

    day = _normalize_day_value(selected)
    if day:
        return day[:7]

    week = _normalize_week_value(selected)
    if week:
        return _week_start(week).strftime("%Y-%m")

    return fallback.strftime("%Y-%m")


def _normalize_day_value(selected: str | None) -> str | None:
    if not selected:
        return None
    try:
        return datetime.strptime(selected[:10], "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return None


def _normalize_month_value(selected: str | None) -> str | None:
    if not selected:
        return None
    try:
        return datetime.strptime(selected[:7], "%Y-%m").strftime("%Y-%m")
    except ValueError:
        return None


def _normalize_week_value(selected: str | None) -> str | None:
    if not selected or "-W" not in selected:
        return None
    try:
        year_text, week_text = selected.split("-W", 1)
        start = datetime.fromisocalendar(int(year_text), int(week_text[:2]), 1)
        return _week_value(start)
    except (ValueError, TypeError):
        return None


def _week_start(week_value: str) -> datetime:
    year_text, week_text = week_value.split("-W", 1)
    return datetime.fromisocalendar(int(year_text), int(week_text), 1)


def _week_value(value: datetime) -> str:
    iso = value.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _dt_text(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _stats_points(
    range_name: str,
    start: datetime,
    end: datetime,
    logs: list[dict[str, object]],
    devices: dict[str, dict[str, object]],
) -> tuple[list[dict[str, float | str]], list[dict[str, float | str]]]:
    if range_name == "week":
        labels = ["一", "二", "三", "四", "五", "六", "日"]
        energy_buckets = {index: 0.0 for index in range(7)}
        temp_buckets: dict[int, list[float]] = {index: [] for index in range(7)}
        for log in logs:
            moment = _parse_log_time(log["timestamp"])
            bucket = max(0, min(6, (moment.date() - start.date()).days))
            energy_buckets[bucket] += _estimate_log_energy(log, devices)
            temp_buckets[bucket].append(float(log["temperature"]))
        return (
            [{"label": labels[index], "value": round(energy_buckets[index], 1)} for index in range(7)],
            [
                {"timestamp": (start + timedelta(days=index)).strftime("%Y-%m-%d"), "value": round(_average(temp_buckets[index]), 1)}
                for index in range(7)
                if temp_buckets[index]
            ],
        )

    if range_name == "month":
        days = (end - start).days
        bucket_count = max(4, (days + 6) // 7)
        energy_buckets = {index: 0.0 for index in range(bucket_count)}
        temp_buckets: dict[int, list[float]] = {index: [] for index in range(bucket_count)}
        for log in logs:
            moment = _parse_log_time(log["timestamp"])
            bucket = max(0, min(bucket_count - 1, (moment.day - 1) // 7))
            energy_buckets[bucket] += _estimate_log_energy(log, devices)
            temp_buckets[bucket].append(float(log["temperature"]))
        return (
            [{"label": f"{index + 1}周", "value": round(energy_buckets[index], 1)} for index in range(bucket_count)],
            [
                {"timestamp": f"{start.strftime('%Y-%m')}-{index + 1}周", "value": round(_average(temp_buckets[index]), 1)}
                for index in range(bucket_count)
                if temp_buckets[index]
            ],
        )

    day_windows = [
        ("00", 0, 3),
        ("04", 4, 7),
        ("08", 8, 11),
        ("12", 12, 15),
        ("16", 16, 19),
        ("20", 20, 21),
        ("24", 22, 23),
    ]
    energy_buckets = {label: 0.0 for label, _, _ in day_windows}
    temp_buckets: dict[str, list[float]] = {label: [] for label, _, _ in day_windows}
    for log in logs:
        moment = _parse_log_time(log["timestamp"])
        for label, start_hour, end_hour in day_windows:
            if start_hour <= moment.hour <= end_hour:
                energy_buckets[label] += _estimate_log_energy(log, devices)
                temp_buckets[label].append(float(log["temperature"]))
                break
    return (
        [{"label": label, "value": round(energy_buckets[label], 1)} for label, _, _ in day_windows],
        [
            {"timestamp": f"{start.strftime('%Y-%m-%d')} {label}:00", "value": round(_average(temp_buckets[label]), 1)}
            for label, _, _ in day_windows
            if temp_buckets[label]
        ],
    )


def _stats_usage(logs: list[dict[str, object]], devices: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    light_hours = sum(1 for log in logs if log["light"] == "on")
    fan_hours = sum(1 for log in logs if log["fan"] == "on")
    ac_hours = sum(1 for log in logs if float(log["temperature"]) >= 27.5)
    light = devices.get("light", {"name": "客厅灯"})
    fan = devices.get("fan", {"name": "风扇"})
    ac = devices.get("ac", {"name": "空调"})
    return [
        {"name": light["name"], "hours": round(light_hours, 1), "color": "#12c8b7"},
        {"name": fan["name"], "hours": round(fan_hours, 1), "color": "#00a89c"},
        {"name": ac["name"], "hours": round(ac_hours, 1), "color": "#111313"},
    ]


def _estimate_log_energy(log: dict[str, object], devices: dict[str, dict[str, object]]) -> float:
    light_power = float(devices.get("light", {}).get("power_watts") or 45)
    fan_power = float(devices.get("fan", {}).get("power_watts") or 30)
    ac_power = float(devices.get("ac", {}).get("power_watts") or 900)
    temperature = float(log["temperature"])
    energy = 0.0
    if log["light"] == "on":
        energy += light_power * (float(log["light_brightness"]) / 100) / 1000
    if log["fan"] == "on":
        energy += fan_power / 1000
    if temperature >= 27.5:
        load_factor = min(0.82, 0.34 + (temperature - 27.5) * 0.045)
        energy += ac_power * load_factor / 1000
    return energy


def _parse_log_time(value: object) -> datetime:
    return datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")


def _average(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


async def _save_upload(upload_dir: Path, image: UploadFile) -> str:
    safe_name = Path(image.filename or "upload.jpg").name
    filename = f"{uuid.uuid4().hex}-{safe_name}"
    path = upload_dir / filename
    data = await image.read()
    path.write_bytes(data)
    return str(path)


def _bbox_to_yolo_label(label: str, bbox: str | None) -> str | None:
    if not bbox:
        return None
    from .recognition import YOLO_OBJECT_LABELS

    if label not in YOLO_OBJECT_LABELS:
        raise ValueError(f"unsupported object label: {label}")
    try:
        x, y, width, height = [float(value.strip()) for value in bbox.split(",")]
    except ValueError as exc:
        raise ValueError("bbox must be x,y,width,height in normalized 0..1 coordinates") from exc
    if width <= 0 or height <= 0:
        raise ValueError("bbox width and height must be positive")
    if any(value < 0 or value > 1 for value in (x, y, width, height)):
        raise ValueError("bbox values must be normalized 0..1 coordinates")
    x_center = x + width / 2
    y_center = y + height / 2
    if x_center > 1 or y_center > 1:
        raise ValueError("bbox must stay inside the image")
    return f"{YOLO_OBJECT_LABELS.index(label)} {x_center:.6f} {y_center:.6f} {width:.6f} {height:.6f}"


def _camera_sources_payload() -> dict[str, object]:
    provided_model_dir = Path("yolo/xiaofangshuanAndMiehuoqi")
    return {
        "sources": [
            {
                "id": "local-browser-camera",
                "name": "本机默认摄像头",
                "type": "browser_media",
                "status": "available_in_frontend",
                "description": "前端点击摄像头卡片后通过 navigator.mediaDevices.getUserMedia 调用。",
            },
            {
                "id": "arduino-camera-upload",
                "name": "Arduino 摄像头模块",
                "type": "hardware_upload",
                "status": "reserved",
                "device_id": DEFAULT_HARDWARE_ID,
                "upload_endpoint": "/api/hardware/image",
                "description": "硬件组后续把摄像头拍照结果按 multipart/form-data 上传到后端。",
            },
        ],
        "arduino": {
            "board": "Arduino Uno R3",
            "connection": "USB COM 连接电脑；软件组当前以 HTTP 接口和模拟器承接数据。",
            "modules": [
                "RFID射频模块",
                "监控摄像头模块",
                "电动控制模块",
                "语音模块",
                "温湿度传感器",
                "烟雾传感器",
                "风扇/伺服电机",
                "LED灯",
                "门窗状态传感器",
            ],
            "pwm_pins": ["3", "5", "6", "9", "10", "11"],
            "default_device_id": DEFAULT_HARDWARE_ID,
        },
        "object_model": {
            "targets": ["drone", "fire_extinguisher", "fire_hydrant"],
            "target_names": ["无人机", "灭火器", "消防栓"],
            "provided_model_dir": str(provided_model_dir),
            "provided_model_dir_exists": provided_model_dir.exists(),
            "weights_path": str(DEFAULT_OBJECT_WEIGHTS_PATH),
            "weights_available": DEFAULT_OBJECT_WEIGHTS_PATH.exists(),
            "note": "人脸识别算法和权重暂未接入，当前人脸流程使用白名单 token/demo fallback。",
        },
    }


def _resolve_ambiguous_member(
    match: dict[str, object],
    repo: SmartHomeRepository,
    user_id: str = DEFAULT_ACCOUNT_ID,
) -> tuple[dict[str, object], str, float] | None:
    candidates = match.get("candidates")
    if not isinstance(candidates, list):
        return None

    authorized_matches: list[tuple[dict[str, object], str, float]] = []
    seen_tokens: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        token = _unscoped_face_token(user_id, str(candidate.get("face_token", "")))
        if not token or token in seen_tokens:
            continue
        seen_tokens.add(token)
        member = repo.find_member_by_face(token, user_id)
        if member and member["authorized"]:
            authorized_matches.append((member, token, float(candidate.get("confidence", match.get("confidence", 0.0)))))

    if len(authorized_matches) == 1:
        return authorized_matches[0]
    return None


def _demo_face_member(face_token: str) -> dict[str, object] | None:
    demo_members = {
        "zhang": {"id": "demo-zhang", "name": "张同学", "avatar": "张", "color": "#7c4dff"},
        "li": {"id": "demo-li", "name": "李同学", "avatar": "李", "color": "#ff7a59"},
    }
    member = demo_members.get(face_token)
    if member is None:
        return None
    return {
        **member,
        "role": "演示成员",
        "authorized": True,
        "face_token": face_token,
        "gender": "",
        "phone": "",
        "photo_path": "",
        "created_at": "",
        "updated_at": "",
        "photo_url": "",
    }


app = create_app()
