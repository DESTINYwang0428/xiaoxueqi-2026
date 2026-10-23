from __future__ import annotations

import json
import sqlite3
import hashlib
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


DEFAULT_HARDWARE_ID = "arduino-uno-01"
DEFAULT_ACCOUNT_ID = ""


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _hours_in_year(year: int) -> int:
    start = datetime(year, 1, 1)
    end = datetime(year + 1, 1, 1)
    return int((end - start).total_seconds() // 3600)


class SmartHomeRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()
        self.seed_defaults()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS members (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    authorized INTEGER NOT NULL,
                    face_token TEXT NOT NULL,
                    avatar TEXT NOT NULL,
                    color TEXT NOT NULL,
                    gender TEXT NOT NULL DEFAULT '',
                    phone TEXT NOT NULL DEFAULT '',
                    photo_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    phone TEXT NOT NULL DEFAULT '',
                    avatar_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT NOT NULL,
                    user_id TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    type TEXT NOT NULL,
                    room TEXT NOT NULL,
                    status TEXT NOT NULL,
                    brightness INTEGER,
                    power_watts REAL,
                    last_seen TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, id)
                );

                CREATE TABLE IF NOT EXISTS status_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL DEFAULT '',
                    device_id TEXT NOT NULL,
                    temperature REAL NOT NULL,
                    light TEXT NOT NULL,
                    light_brightness INTEGER NOT NULL,
                    door TEXT NOT NULL,
                    window TEXT NOT NULL,
                    fan TEXT NOT NULL,
                    source TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS commands (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL DEFAULT '',
                    hardware_id TEXT NOT NULL,
                    device TEXT NOT NULL,
                    action TEXT NOT NULL,
                    value INTEGER,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL,
                    message TEXT,
                    created_at TEXT NOT NULL,
                    sent_at TEXT,
                    acked_at TEXT
                );

                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL DEFAULT '',
                    type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    source TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS recognition_results (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL DEFAULT '',
                    kind TEXT NOT NULL,
                    label TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    image_path TEXT,
                    camera_id TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS automation_rules (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    trigger_name TEXT NOT NULL,
                    action_name TEXT NOT NULL,
                    enabled INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_status_logs_timestamp
                ON status_logs(timestamp);
                """
            )
            self._ensure_account_columns(conn)
            self._ensure_member_columns(conn)
            self._ensure_account_indexes(conn)

    def _ensure_account_columns(self, conn: sqlite3.Connection) -> None:
        self._ensure_members_account_schema(conn)
        self._ensure_devices_account_schema(conn)
        for table in ("members", "status_logs", "commands", "events", "recognition_results"):
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if "user_id" not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")
        self._assign_legacy_members_to_matching_users(conn)

    def _ensure_members_account_schema(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute("PRAGMA table_info(members)").fetchall()
        if not rows:
            return
        columns = {row["name"] for row in rows}
        has_legacy_face_unique = False
        for index in conn.execute("PRAGMA index_list(members)").fetchall():
            if not index["unique"]:
                continue
            index_columns = [item["name"] for item in conn.execute(f"PRAGMA index_info({index['name']})").fetchall()]
            if index_columns == ["face_token"]:
                has_legacy_face_unique = True
                break
        if "user_id" in columns and not has_legacy_face_unique:
            return

        if "user_id" not in columns:
            conn.execute("ALTER TABLE members ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")

        conn.execute("ALTER TABLE members RENAME TO members_legacy")
        conn.execute(
            """
            CREATE TABLE members (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                authorized INTEGER NOT NULL,
                face_token TEXT NOT NULL,
                avatar TEXT NOT NULL,
                color TEXT NOT NULL,
                gender TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                photo_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO members
            (id, user_id, name, role, authorized, face_token, avatar, color, gender, phone, photo_path, created_at, updated_at)
            SELECT
                id,
                COALESCE(user_id, ''),
                name,
                role,
                authorized,
                face_token,
                avatar,
                color,
                COALESCE(gender, ''),
                COALESCE(phone, ''),
                COALESCE(photo_path, ''),
                COALESCE(created_at, ''),
                COALESCE(updated_at, '')
            FROM members_legacy
            """
        )
        conn.execute("DROP TABLE members_legacy")

    def _ensure_devices_account_schema(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute("PRAGMA table_info(devices)").fetchall()
        if not rows:
            return
        columns = {row["name"] for row in rows}
        primary_key_columns = [row["name"] for row in sorted((row for row in rows if row["pk"]), key=lambda item: item["pk"])]
        if "user_id" in columns and primary_key_columns == ["user_id", "id"]:
            return

        if "user_id" not in columns:
            conn.execute("ALTER TABLE devices ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")

        conn.execute("ALTER TABLE devices RENAME TO devices_legacy")
        conn.execute(
            """
            CREATE TABLE devices (
                id TEXT NOT NULL,
                user_id TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                room TEXT NOT NULL,
                status TEXT NOT NULL,
                brightness INTEGER,
                power_watts REAL,
                last_seen TEXT,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, id)
            )
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO devices
            (id, user_id, name, type, room, status, brightness, power_watts, last_seen, updated_at)
            SELECT id, COALESCE(user_id, ''), name, type, room, status, brightness, power_watts, last_seen, updated_at
            FROM devices_legacy
            """
        )
        conn.execute("DROP TABLE devices_legacy")

    def _assign_legacy_members_to_matching_users(self, conn: sqlite3.Connection) -> None:
        users = conn.execute("SELECT id, username, display_name FROM users ORDER BY created_at, id").fetchall()
        if not users:
            return
        for member in conn.execute("SELECT id, name FROM members WHERE COALESCE(user_id, '') = ''").fetchall():
            matched = next(
                (
                    user
                    for user in users
                    if user["username"] == member["name"] or user["display_name"] == member["name"]
                ),
                None,
            )
            if matched is not None:
                conn.execute("UPDATE members SET user_id = ? WHERE id = ?", (matched["id"], member["id"]))

    def _ensure_account_indexes(self, conn: sqlite3.Connection) -> None:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_members_user_name ON members(user_id, name COLLATE NOCASE)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_members_user_face_token ON members(user_id, face_token)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_devices_user_room ON devices(user_id, room)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_timestamp ON events(user_id, timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_recognition_user_created ON recognition_results(user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_commands_user_status ON commands(user_id, status)")

    def _ensure_member_columns(self, conn: sqlite3.Connection) -> None:
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(members)").fetchall()}
        required = {
            "gender": "TEXT NOT NULL DEFAULT ''",
            "phone": "TEXT NOT NULL DEFAULT ''",
            "photo_path": "TEXT NOT NULL DEFAULT ''",
            "created_at": "TEXT NOT NULL DEFAULT ''",
            "updated_at": "TEXT NOT NULL DEFAULT ''",
        }
        for column, definition in required.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE members ADD COLUMN {column} {definition}")

    def seed_defaults(self) -> None:
        timestamp = now_text()
        with self.connect() as conn:
            conn.execute(
                """
                DELETE FROM members
                WHERE id IN ('member-zhang', 'member-li', 'member-guest')
                  AND face_token IN ('zhang', 'li', 'stranger')
                """,
            )
            conn.execute(
                """
                UPDATE members
                SET
                    gender = COALESCE(gender, ''),
                    phone = COALESCE(phone, ''),
                    photo_path = COALESCE(photo_path, ''),
                    created_at = CASE WHEN COALESCE(created_at, '') = '' THEN ? ELSE created_at END,
                    updated_at = CASE WHEN COALESCE(updated_at, '') = '' THEN ? ELSE updated_at END
                """,
                (timestamp, timestamp),
            )

            conn.executemany(
                """
                INSERT OR IGNORE INTO devices
                (id, user_id, name, type, room, status, brightness, power_watts, last_seen, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                _default_devices(timestamp, DEFAULT_ACCOUNT_ID),
            )
            conn.execute(
                """
                UPDATE devices
                SET room = ?, updated_at = ?
                WHERE user_id = ? AND id = ? AND room <> ?
                """,
                ("客厅", timestamp, DEFAULT_ACCOUNT_ID, "door", "客厅"),
            )

            rules = [
                (
                    "bulb-turns-light-on",
                    "灯泡识别开灯",
                    "摄像头识别到灯泡后，自动下发开灯命令。",
                    "object:light_bulb",
                    "command:light:on",
                    1,
                    timestamp,
                ),
                (
                    "hot-room-turns-fan-on",
                    "高温自动开风扇",
                    "室内温度高于 30 摄氏度时自动开启风扇。",
                    "temperature:gt:30",
                    "command:fan:on",
                    1,
                    timestamp,
                ),
                (
                    "face-opens-door",
                    "授权人脸开门",
                    "授权成员识别成功后自动下发开门命令。",
                    "face:authorized",
                    "command:door:open",
                    1,
                    timestamp,
                ),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO automation_rules
                (id, name, description, trigger_name, action_name, enabled, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rules,
            )

            expected_seed_rows = _hours_in_year(datetime.now().year)
            row = conn.execute("SELECT COUNT(*) AS count FROM status_logs WHERE source = 'seed-year-v3'").fetchone()
            if row["count"] < expected_seed_rows:
                conn.execute("DELETE FROM status_logs WHERE source IN ('seed', 'seed-year', 'seed-year-v2', 'seed-year-v3')")
                self._seed_status_logs(conn)

    def _seed_status_logs(self, conn: sqlite3.Connection) -> None:
        year = datetime.now().year
        base = datetime(year, 1, 1)
        end = datetime(year + 1, 1, 1)
        rows = []
        total_hours = int((end - base).total_seconds() // 3600)
        for index in range(total_hours):
            current = base + timedelta(hours=index)
            hour = current.hour
            day_of_year = current.timetuple().tm_yday
            weekday = current.weekday()
            seasonal = math.sin(((day_of_year - 20) / 365) * math.tau) * 5.2
            daily_wave = math.sin(((hour - 6) / 24) * math.tau) * 2.8
            weekday_offset = [0.0, 0.4, -0.2, 0.7, 0.2, 1.0, 0.8][weekday]
            date_jitter = ((day_of_year * 17) % 11 - 5) * 0.13
            temperature = round(24.2 + seasonal + daily_wave + weekday_offset + date_jitter, 1)
            light_on = hour in (6, 7, 18, 19, 20, 21, 22, 23) or (weekday >= 5 and hour in (9, 10, 11))
            brightness = 35 + ((day_of_year + hour * 9) % 61) if light_on else 0
            fan_on = temperature >= 27.0 and 10 <= hour <= 23
            door_open = hour in (7, 8, 18, 19)
            window_open = 19.0 <= temperature <= 28.0 and hour in (9, 10, 15, 16)
            stamp = current.strftime("%Y-%m-%d %H:%M:%S")
            rows.append(
                (
                    DEFAULT_ACCOUNT_ID,
                    DEFAULT_HARDWARE_ID,
                    temperature,
                    "on" if light_on else "off",
                    brightness,
                    "open" if door_open else "closed",
                    "open" if window_open else "closed",
                    "on" if fan_on else "off",
                    "seed-year-v3",
                    stamp,
                )
            )
        conn.executemany(
            """
            INSERT INTO status_logs
            (user_id, device_id, temperature, light, light_brightness, door, window, fan, source, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    def add_status(self, payload: dict[str, Any], user_id: str = DEFAULT_ACCOUNT_ID) -> dict[str, Any]:
        timestamp = payload.get("timestamp") or now_text()
        source = payload.get("source") or "hardware"
        with self.connect() as conn:
            self._ensure_user_devices(conn, user_id)
            conn.execute(
                """
                INSERT INTO status_logs
                (user_id, device_id, temperature, light, light_brightness, door, window, fan, source, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    payload["device_id"],
                    payload["temperature"],
                    payload["light"],
                    payload["light_brightness"],
                    payload["door"],
                    payload["window"],
                    payload["fan"],
                    source,
                    timestamp,
                ),
            )
            self._update_device(conn, "light", payload["light"], payload["light_brightness"], timestamp, user_id)
            self._update_device(conn, "door", payload["door"], None, timestamp, user_id)
            self._update_device(conn, "window", payload["window"], None, timestamp, user_id)
            self._update_device(conn, "fan", payload["fan"], None, timestamp, user_id)
            self._update_device(conn, "camera", "online", None, timestamp, user_id)
        return self.latest_status(user_id)

    def _update_device(
        self,
        conn: sqlite3.Connection,
        device_id: str,
        status: str,
        brightness: int | None,
        timestamp: str,
        user_id: str = DEFAULT_ACCOUNT_ID,
    ) -> None:
        if brightness is None:
            conn.execute(
                "UPDATE devices SET status = ?, last_seen = ?, updated_at = ? WHERE user_id = ? AND id = ?",
                (status, timestamp, timestamp, user_id, device_id),
            )
        else:
            conn.execute(
                "UPDATE devices SET status = ?, brightness = ?, last_seen = ?, updated_at = ? WHERE user_id = ? AND id = ?",
                (status, brightness, timestamp, timestamp, user_id, device_id),
            )

    def latest_status(self, user_id: str = DEFAULT_ACCOUNT_ID) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM status_logs WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
        return dict(row) if row else {}

    def status_logs_between(self, start: str, end: str, user_id: str = DEFAULT_ACCOUNT_ID) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM status_logs
                WHERE user_id = ? AND timestamp >= ? AND timestamp < ?
                ORDER BY timestamp
                """,
                (user_id, start, end),
            ).fetchall()
        return [dict(row) for row in rows]

    def _ensure_user_devices(self, conn: sqlite3.Connection, user_id: str) -> None:
        if user_id == DEFAULT_ACCOUNT_ID:
            return
        row = conn.execute("SELECT COUNT(*) AS count FROM devices WHERE user_id = ?", (user_id,)).fetchone()
        if row["count"]:
            return
        timestamp = now_text()
        conn.executemany(
            """
            INSERT OR IGNORE INTO devices
            (id, user_id, name, type, room, status, brightness, power_watts, last_seen, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _default_devices(timestamp, user_id),
        )

    def list_devices(self, user_id: str = DEFAULT_ACCOUNT_ID) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            self._ensure_user_devices(conn, user_id)
            rows = conn.execute("SELECT * FROM devices WHERE user_id = ? ORDER BY room, id", (user_id,)).fetchall()
        return {row["id"]: dict(row) for row in rows}

    def add_device(self, device: dict[str, Any], user_id: str = DEFAULT_ACCOUNT_ID) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            self._ensure_user_devices(conn, user_id)
            conn.execute(
                """
                INSERT INTO devices
                (id, user_id, name, type, room, status, brightness, power_watts, last_seen, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    device["id"],
                    user_id,
                    device["name"],
                    device["type"],
                    device["room"],
                    device.get("status", "off"),
                    device.get("brightness"),
                    device.get("power_watts", 0),
                    timestamp,
                    timestamp,
                ),
            )
            row = conn.execute("SELECT * FROM devices WHERE user_id = ? AND id = ?", (user_id, device["id"])).fetchone()
        return dict(row)

    def delete_device(self, device_id: str, user_id: str = DEFAULT_ACCOUNT_ID) -> bool:
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM devices WHERE user_id = ? AND id = ?", (user_id, device_id))
        return cursor.rowcount > 0

    def list_members(self, user_id: str = DEFAULT_ACCOUNT_ID) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM members WHERE user_id = ? ORDER BY authorized DESC, name",
                (user_id,),
            ).fetchall()
        return [self._member_to_api(row) for row in rows]

    def add_member(self, member: dict[str, Any], user_id: str = DEFAULT_ACCOUNT_ID) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO members
                    (id, user_id, name, role, authorized, face_token, avatar, color, gender, phone, photo_path, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        member["id"],
                        user_id,
                        member["name"],
                        member.get("role", "成员"),
                        1 if member.get("authorized", True) else 0,
                        member["face_token"],
                        member.get("avatar") or member["name"][:1],
                        member.get("color", "#7c4dff"),
                        member.get("gender", ""),
                        member.get("phone", ""),
                        member.get("photo_path", ""),
                        member.get("created_at", timestamp),
                        member.get("updated_at", timestamp),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("member already exists for this account") from exc
        return self.find_member_by_face(member["face_token"], user_id) or member

    def delete_member(self, member_id: str, user_id: str = DEFAULT_ACCOUNT_ID) -> bool:
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM members WHERE user_id = ? AND id = ?", (user_id, member_id))
        return cursor.rowcount > 0

    def find_member_by_face(self, face_token: str, user_id: str | None = DEFAULT_ACCOUNT_ID) -> dict[str, Any] | None:
        with self.connect() as conn:
            if user_id is None:
                row = conn.execute("SELECT * FROM members WHERE face_token = ? ORDER BY updated_at DESC LIMIT 1", (face_token,)).fetchone()
            else:
                row = conn.execute("SELECT * FROM members WHERE user_id = ? AND face_token = ?", (user_id, face_token)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["authorized"] = bool(data["authorized"])
        photo_path = data.get("photo_path") or ""
        data["photo_url"] = f"/uploads/{Path(photo_path).name}" if photo_path else ""
        return data

    def _member_to_api(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["authorized"] = bool(data["authorized"])
        photo_path = data.get("photo_path") or ""
        data["photo_url"] = f"/uploads/{Path(photo_path).name}" if photo_path else ""
        return data

    def register_user(self, username: str, password: str, display_name: str, phone: str = "", avatar_path: str = "") -> dict[str, Any]:
        timestamp = now_text()
        user_id = f"user-{hashlib.sha256((username + timestamp).encode('utf-8')).hexdigest()[:10]}"
        with self.connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO users
                    (id, username, password_hash, display_name, phone, avatar_path, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, username, _hash_password(password), display_name, phone, avatar_path, timestamp, timestamp),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("username already exists") from exc
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user_to_api(row)

    def login_user(self, username: str, password: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not row or row["password_hash"] != _hash_password(password):
            return None
        return _user_to_api(row)

    def update_user_profile(
        self,
        user_id: str,
        display_name: str | None = None,
        phone: str | None = None,
        avatar_path: str | None = None,
    ) -> dict[str, Any] | None:
        timestamp = now_text()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return None
            conn.execute(
                """
                UPDATE users
                SET display_name = ?, phone = ?, avatar_path = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    display_name if display_name is not None else row["display_name"],
                    phone if phone is not None else row["phone"],
                    avatar_path if avatar_path is not None else row["avatar_path"],
                    timestamp,
                    user_id,
                ),
            )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user_to_api(updated)

    def create_command(
        self,
        command_id: str,
        device: str,
        action: str,
        value: int | None,
        reason: str,
        hardware_id: str = DEFAULT_HARDWARE_ID,
        user_id: str = DEFAULT_ACCOUNT_ID,
    ) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            self._ensure_user_devices(conn, user_id)
            conn.execute(
                """
                INSERT INTO commands
                (id, user_id, hardware_id, device, action, value, reason, status, message, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', '', ?)
                """,
                (command_id, user_id, hardware_id, device, action, value, reason, timestamp),
            )
        return self.get_command(command_id)

    def get_command(self, command_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM commands WHERE id = ?", (command_id,)).fetchone()
        return self._command_to_api(dict(row))

    def fetch_pending_commands(self, hardware_id: str) -> list[dict[str, Any]]:
        timestamp = now_text()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM commands
                WHERE hardware_id = ? AND status IN ('pending', 'sent')
                ORDER BY created_at ASC
                """,
                (hardware_id,),
            ).fetchall()
            ids = [row["id"] for row in rows if row["status"] == "pending"]
            if ids:
                conn.executemany(
                    "UPDATE commands SET status = 'sent', sent_at = ? WHERE id = ?",
                    [(timestamp, command_id) for command_id in ids],
                )
            rows = conn.execute(
                """
                SELECT * FROM commands
                WHERE hardware_id = ? AND status = 'sent'
                ORDER BY created_at ASC
                """,
                (hardware_id,),
            ).fetchall()
        return [self._command_to_api(dict(row)) for row in rows]

    def ack_command(self, command_id: str, status: str, message: str) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM commands WHERE id = ?", (command_id,)).fetchone()
            if row is None:
                raise KeyError(command_id)
            conn.execute(
                "UPDATE commands SET status = ?, message = ?, acked_at = ? WHERE id = ?",
                (status, message, timestamp, command_id),
            )
            if status == "acked":
                command = dict(row)
                device_status = self._status_from_action(command["action"])
                self._update_device(conn, command["device"], device_status, command["value"], timestamp, command.get("user_id") or DEFAULT_ACCOUNT_ID)
        return self.get_command(command_id)

    def _status_from_action(self, action: str) -> str:
        if action in {"on", "off", "open", "closed", "close"}:
            return "closed" if action == "close" else action
        return action

    def _command_to_api(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "command_id": row["id"],
            "user_id": row.get("user_id") or DEFAULT_ACCOUNT_ID,
            "hardware_id": row["hardware_id"],
            "device": row["device"],
            "action": row["action"],
            "value": row["value"],
            "reason": row["reason"],
            "status": row["status"],
            "message": row.get("message") or "",
            "created_at": row["created_at"],
        }

    def add_event(
        self,
        event_id: str,
        event_type: str,
        title: str,
        detail: str,
        severity: str = "info",
        source: str = "system",
        user_id: str = DEFAULT_ACCOUNT_ID,
    ) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO events (id, user_id, type, title, detail, severity, source, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, user_id, event_type, title, detail, severity, source, timestamp),
            )
        return {
            "id": event_id,
            "user_id": user_id,
            "type": event_type,
            "title": title,
            "detail": detail,
            "severity": severity,
            "source": source,
            "timestamp": timestamp,
        }

    def list_events(self, limit: int = 50, user_id: str = DEFAULT_ACCOUNT_ID) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE user_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def add_recognition(
        self,
        result_id: str,
        kind: str,
        label: str,
        confidence: float,
        camera_id: str,
        image_path: str | None,
        raw: dict[str, Any],
        user_id: str = DEFAULT_ACCOUNT_ID,
    ) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO recognition_results
                (id, user_id, kind, label, confidence, image_path, camera_id, raw_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (result_id, user_id, kind, label, confidence, image_path, camera_id, json.dumps(raw, ensure_ascii=False), timestamp),
            )
        return {
            "id": result_id,
            "user_id": user_id,
            "kind": kind,
            "label": label,
            "confidence": confidence,
            "camera_id": camera_id,
            "image_path": image_path,
            "created_at": timestamp,
        }

    def list_recognitions(self, limit: int = 20, user_id: str = DEFAULT_ACCOUNT_ID) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM recognition_results WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def is_rule_enabled(self, rule_id: str) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT enabled FROM automation_rules WHERE id = ?", (rule_id,)).fetchone()
        return bool(row and row["enabled"])

    def toggle_rule(self, rule_id: str, enabled: bool) -> dict[str, Any]:
        timestamp = now_text()
        with self.connect() as conn:
            conn.execute(
                "UPDATE automation_rules SET enabled = ?, updated_at = ? WHERE id = ?",
                (1 if enabled else 0, timestamp, rule_id),
            )
            row = conn.execute("SELECT * FROM automation_rules WHERE id = ?", (rule_id,)).fetchone()
        if row is None:
            raise KeyError(rule_id)
        data = dict(row)
        data["enabled"] = bool(data["enabled"])
        return data

    def list_rules(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM automation_rules ORDER BY id").fetchall()
        return [{**dict(row), "enabled": bool(row["enabled"])} for row in rows]

    def history(self, metric: str, start: str | None, end: str | None, user_id: str = DEFAULT_ACCOUNT_ID) -> list[dict[str, Any]]:
        columns = {
            "temperature": "temperature",
            "light_brightness": "light_brightness",
        }
        if metric not in columns:
            raise ValueError(metric)
        sql = f"SELECT timestamp, {columns[metric]} AS value FROM status_logs WHERE user_id = ?"
        args: list[Any] = [user_id]
        if start:
            sql += " AND timestamp >= ?"
            args.append(start)
        if end:
            sql += " AND timestamp <= ?"
            args.append(end)
        sql += " ORDER BY timestamp ASC"
        with self.connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [dict(row) for row in rows]


def _default_devices(timestamp: str, user_id: str = DEFAULT_ACCOUNT_ID) -> list[tuple[Any, ...]]:
    return [
        ("light", user_id, "客厅灯", "light", "客厅", "on", 66, 45.0, timestamp, timestamp),
        ("fan", user_id, "风扇", "fan", "客厅", "off", None, 30.0, timestamp, timestamp),
        ("ac", user_id, "空调", "ac", "客厅", "on", None, 900.0, timestamp, timestamp),
        ("door", user_id, "入户门", "door", "客厅", "closed", None, 8.0, timestamp, timestamp),
        ("window", user_id, "窗户", "window", "客厅", "closed", None, 0.0, timestamp, timestamp),
        ("camera", user_id, "客厅摄像头", "camera", "客厅", "online", None, 5.0, timestamp, timestamp),
        ("bedroom-light", user_id, "卧室灯", "light", "卧室", "off", 100, 35.0, timestamp, timestamp),
        ("bedroom-fan", user_id, "卧室风扇", "fan", "卧室", "off", None, 25.0, timestamp, timestamp),
        ("bedroom-camera", user_id, "卧室摄像头", "camera", "卧室", "online", None, 5.0, timestamp, timestamp),
        ("bedroom-window", user_id, "卧室窗户", "window", "卧室", "closed", None, 0.0, timestamp, timestamp),
        ("kitchen-light", user_id, "厨房灯", "light", "厨房", "off", 100, 30.0, timestamp, timestamp),
        ("kitchen-ac", user_id, "厨房空调", "ac", "厨房", "off", None, 750.0, timestamp, timestamp),
        ("kitchen-camera", user_id, "厨房摄像头", "camera", "厨房", "online", None, 5.0, timestamp, timestamp),
        ("kitchen-door", user_id, "厨房门", "door", "厨房", "closed", None, 6.0, timestamp, timestamp),
    ]


def _hash_password(password: str) -> str:
    return hashlib.sha256(f"smart-home:{password}".encode("utf-8")).hexdigest()


def _user_to_api(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data.pop("password_hash", None)
    avatar_path = data.get("avatar_path") or ""
    data["avatar_url"] = f"/uploads/{Path(avatar_path).name}" if avatar_path else ""
    return data
