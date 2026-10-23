from __future__ import annotations

import hashlib
import math
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "backend" / "data" / "smart_home.db"
DEFAULT_ACCOUNT_ID = ""
TEST_USERNAME = "test"
TEST_PASSWORD = "123456"
TEST_USER_ID = "user-test-demo"
DEFAULT_HARDWARE_ID = "arduino-uno-01"
SEED_SOURCE = "seed-year-v3"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str) -> str:
    return hashlib.sha256(f"smart-home:{password}".encode("utf-8")).hexdigest()


def hours_in_year(year: int) -> int:
    start = datetime(year, 1, 1)
    end = datetime(year + 1, 1, 1)
    return int((end - start).total_seconds() // 3600)


def default_devices(timestamp: str, user_id: str) -> list[tuple[object, ...]]:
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


def generated_status_rows(year: int, user_id: str) -> list[tuple[object, ...]]:
    base = datetime(year, 1, 1)
    rows: list[tuple[object, ...]] = []
    for index in range(hours_in_year(year)):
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
        rows.append(
            (
                user_id,
                DEFAULT_HARDWARE_ID,
                temperature,
                "on" if light_on else "off",
                brightness,
                "open" if door_open else "closed",
                "open" if window_open else "closed",
                "on" if fan_on else "off",
                SEED_SOURCE,
                current.strftime("%Y-%m-%d %H:%M:%S"),
            )
        )
    return rows


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_test_user(conn: sqlite3.Connection) -> str:
    timestamp = now_text()
    password_hash = hash_password(TEST_PASSWORD)
    row = conn.execute("SELECT * FROM users WHERE username = ?", (TEST_USERNAME,)).fetchone()
    if row:
        user_id = row["id"]
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, display_name = ?, phone = ?, updated_at = ?
            WHERE id = ?
            """,
            (password_hash, "测试账号", "13800138000", timestamp, user_id),
        )
        return str(user_id)

    user_id = TEST_USER_ID
    conflict = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
    if conflict:
        user_id = f"user-{hashlib.sha256((TEST_USERNAME + timestamp).encode('utf-8')).hexdigest()[:10]}"
    conn.execute(
        """
        INSERT INTO users (id, username, password_hash, display_name, phone, avatar_path, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, '', ?, ?)
        """,
        (user_id, TEST_USERNAME, password_hash, "测试账号", "13800138000", timestamp, timestamp),
    )
    return user_id


def ensure_devices(conn: sqlite3.Connection, user_id: str) -> int:
    timestamp = now_text()
    count = conn.execute("SELECT COUNT(*) AS count FROM devices WHERE user_id = ?", (user_id,)).fetchone()["count"]
    if count:
        return int(count)

    default_rows = conn.execute(
        """
        SELECT id, name, type, room, status, brightness, power_watts, last_seen, updated_at
        FROM devices
        WHERE user_id = ?
        ORDER BY room, id
        """,
        (DEFAULT_ACCOUNT_ID,),
    ).fetchall()
    if default_rows:
        rows = [
            (
                row["id"],
                user_id,
                row["name"],
                row["type"],
                row["room"],
                row["status"],
                row["brightness"],
                row["power_watts"],
                row["last_seen"] or timestamp,
                row["updated_at"] or timestamp,
            )
            for row in default_rows
        ]
    else:
        rows = default_devices(timestamp, user_id)

    conn.executemany(
        """
        INSERT OR IGNORE INTO devices
        (id, user_id, name, type, room, status, brightness, power_watts, last_seen, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return int(conn.execute("SELECT COUNT(*) AS count FROM devices WHERE user_id = ?", (user_id,)).fetchone()["count"])


def ensure_yearly_stats(conn: sqlite3.Connection, user_id: str, year: int) -> int:
    expected = hours_in_year(year)
    start = f"{year}-01-01 00:00:00"
    end = f"{year + 1}-01-01 00:00:00"
    existing = conn.execute(
        """
        SELECT COUNT(*) AS count
        FROM status_logs
        WHERE user_id = ? AND source = ? AND timestamp >= ? AND timestamp < ?
        """,
        (user_id, SEED_SOURCE, start, end),
    ).fetchone()["count"]
    if existing >= expected:
        return int(existing)

    conn.execute(
        """
        DELETE FROM status_logs
        WHERE user_id = ?
          AND source IN ('seed', 'seed-year', 'seed-year-v2', 'seed-year-v3')
          AND timestamp >= ?
          AND timestamp < ?
        """,
        (user_id, start, end),
    )

    default_count = conn.execute(
        """
        SELECT COUNT(*) AS count
        FROM status_logs
        WHERE user_id = ? AND source = ? AND timestamp >= ? AND timestamp < ?
        """,
        (DEFAULT_ACCOUNT_ID, SEED_SOURCE, start, end),
    ).fetchone()["count"]

    if default_count >= expected:
        conn.execute(
            """
            INSERT INTO status_logs
            (user_id, device_id, temperature, light, light_brightness, door, window, fan, source, timestamp)
            SELECT ?, device_id, temperature, light, light_brightness, door, window, fan, source, timestamp
            FROM status_logs
            WHERE user_id = ? AND source = ? AND timestamp >= ? AND timestamp < ?
            ORDER BY timestamp ASC
            """,
            (user_id, DEFAULT_ACCOUNT_ID, SEED_SOURCE, start, end),
        )
    else:
        conn.executemany(
            """
            INSERT INTO status_logs
            (user_id, device_id, temperature, light, light_brightness, door, window, fan, source, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            generated_status_rows(year, user_id),
        )

    return int(
        conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM status_logs
            WHERE user_id = ? AND source = ? AND timestamp >= ? AND timestamp < ?
            """,
            (user_id, SEED_SOURCE, start, end),
        ).fetchone()["count"]
    )


def main() -> int:
    if not DB_PATH.exists():
        print(f"[ERROR] 找不到数据库: {DB_PATH}")
        print("请先运行一键局域网启动.bat，让后端初始化数据库。")
        return 1

    year = datetime.now().year
    with connect() as conn:
        user_id = ensure_test_user(conn)
        device_count = ensure_devices(conn, user_id)
        stats_count = ensure_yearly_stats(conn, user_id, year)
        bounds = conn.execute(
            """
            SELECT MIN(timestamp) AS min_ts, MAX(timestamp) AS max_ts
            FROM status_logs
            WHERE user_id = ? AND source = ?
            """,
            (user_id, SEED_SOURCE),
        ).fetchone()
        conn.commit()

    print("[OK] test账号统计数据已修复")
    print(f"账号: {TEST_USERNAME}")
    print(f"密码: {TEST_PASSWORD}")
    print(f"user_id: {user_id}")
    print(f"设备数量: {device_count}")
    print(f"{year}年统计行数: {stats_count}")
    print(f"统计范围: {bounds['min_ts']} ~ {bounds['max_ts']}")
    print("如果网页已经打开，请重新登录 test / 123456；必要时重启一键局域网服务。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
