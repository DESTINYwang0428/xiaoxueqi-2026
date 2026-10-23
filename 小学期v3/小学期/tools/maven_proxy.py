from __future__ import annotations

import argparse
import hashlib
import mimetypes
import os
import posixpath
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


UPSTREAMS = {
    "google": "https://dl.google.com/dl/android/maven2/",
    "central": "https://repo1.maven.org/maven2/",
    "gradle-plugin": "https://plugins.gradle.org/m2/",
}


def safe_cache_path(cache_dir: Path, repo: str, rel_path: str) -> Path:
    rel_path = posixpath.normpath("/" + rel_path).lstrip("/")
    if rel_path.startswith("../") or rel_path == "..":
        digest = hashlib.sha256(rel_path.encode("utf-8")).hexdigest()
        rel_path = f"unsafe/{digest}"
    return cache_dir / repo / Path(rel_path)


class MavenProxyHandler(BaseHTTPRequestHandler):
    cache_dir: Path

    def do_HEAD(self) -> None:
        self.serve_artifact(send_body=False)

    def do_GET(self) -> None:
        self.serve_artifact(send_body=True)

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stdout.write("%s - %s\n" % (self.log_date_time_string(), fmt % args))
        sys.stdout.flush()

    def serve_artifact(self, send_body: bool) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = parsed.path.strip("/").split("/", 1)
        if len(parts) != 2 or parts[0] not in UPSTREAMS:
            self.send_error(404, "Use /google, /central, or /gradle-plugin")
            return

        repo, rel_path = parts
        cache_path = safe_cache_path(self.cache_dir, repo, rel_path)

        if not cache_path.exists():
            if not self.download_artifact(repo, rel_path, cache_path):
                return

        content_type = mimetypes.guess_type(cache_path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(cache_path.stat().st_size))
        self.end_headers()

        if send_body:
            with cache_path.open("rb") as file:
                while True:
                    chunk = file.read(1024 * 512)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

    def download_artifact(self, repo: str, rel_path: str, cache_path: Path) -> bool:
        upstream_url = urllib.parse.urljoin(UPSTREAMS[repo], rel_path)
        request = urllib.request.Request(
            upstream_url,
            headers={
                "User-Agent": "SmartHomeLocalMavenProxy/1.0",
                "Accept": "*/*",
            },
        )

        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(request, timeout=60) as response:
                tmp_path = cache_path.with_suffix(cache_path.suffix + ".tmp")
                with tmp_path.open("wb") as file:
                    while True:
                        chunk = response.read(1024 * 512)
                        if not chunk:
                            break
                        file.write(chunk)
                os.replace(tmp_path, cache_path)
            return True
        except urllib.error.HTTPError as exc:
            self.send_error(exc.code, f"Upstream HTTP error: {upstream_url}")
        except Exception as exc:  # noqa: BLE001 - this is a tiny local build helper.
            self.send_error(502, f"Upstream fetch failed: {exc}")
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Maven proxy for Android Gradle builds.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=18080, type=int)
    parser.add_argument("--cache-dir", default=".android-maven-cache")
    args = parser.parse_args()

    MavenProxyHandler.cache_dir = Path(args.cache_dir).resolve()
    server = ThreadingHTTPServer((args.host, args.port), MavenProxyHandler)
    print(f"Local Maven proxy listening on http://{args.host}:{args.port}")
    print(f"Cache directory: {MavenProxyHandler.cache_dir}")
    server.serve_forever()


if __name__ == "__main__":
    main()
