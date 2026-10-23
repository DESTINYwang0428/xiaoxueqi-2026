from __future__ import annotations

import argparse
import random
import time
from datetime import datetime

import httpx


def post_status(base_url: str) -> None:
    payload = {
        "device_id": "arduino-uno-01",
        "temperature": round(random.uniform(24.0, 32.5), 1),
        "light": random.choice(["on", "off"]),
        "light_brightness": random.randint(20, 100),
        "door": random.choice(["closed", "closed", "open"]),
        "window": random.choice(["closed", "closed", "open"]),
        "fan": random.choice(["off", "on"]),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    response = httpx.post(f"{base_url}/api/hardware/status", json=payload, timeout=10)
    response.raise_for_status()
    print("status uploaded", response.json()["latest"])


def pull_and_ack(base_url: str) -> None:
    commands = httpx.get(
        f"{base_url}/api/hardware/commands",
        params={"device_id": "arduino-uno-01"},
        timeout=10,
    ).json()
    for command in commands:
        print("command received", command)
        ack = {"command_id": command["command_id"], "status": "acked", "message": "simulator ack"}
        httpx.post(f"{base_url}/api/hardware/ack", json=ack, timeout=10).raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart home hardware simulator")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()

    while True:
        post_status(args.base_url)
        pull_and_ack(args.base_url)
        if not args.loop:
            break
        time.sleep(5)


if __name__ == "__main__":
    main()
