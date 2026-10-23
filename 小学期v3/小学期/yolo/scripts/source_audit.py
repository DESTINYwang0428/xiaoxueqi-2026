from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def audit_sources(
    manifest_path: Path = Path("yolo/data/dataset_sources.json"),
    check_network: bool = False,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    env = env if env is not None else dict(os.environ)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audited = [_audit_source(source, check_network, env) for source in manifest.get("sources", [])]
    return {
        "manifest": str(manifest_path),
        "source_count": len(audited),
        "ready_for_automatic_download": all(item["automatic_download_ready"] for item in audited),
        "sources": audited,
    }


def _audit_source(source: dict[str, Any], check_network: bool, env: dict[str, str]) -> dict[str, Any]:
    provider = str(source.get("provider", ""))
    url = str(source.get("url", ""))
    result = {
        **source,
        "acquisition": "manual_review",
        "automatic_download_ready": False,
        "requires_env": None,
        "requires_extra_dependency": None,
        "record_id": None,
        "network": None,
        "next_command": None,
    }

    if "Roboflow" in provider or "roboflow.com" in url:
        result.update(
            {
                "acquisition": "roboflow_export",
                "requires_env": "ROBOFLOW_API_KEY",
                "automatic_download_ready": bool(env.get("ROBOFLOW_API_KEY")),
                "next_command": (
                    "Export YOLOv8 from Roboflow with ROBOFLOW_API_KEY, then run "
                    "python yolo/scripts/import_objects.py --source path/to/export.zip --target yolo/datasets/smart-home-objects"
                ),
            }
        )
    elif "Hugging Face" in provider or "huggingface.co/datasets/" in url:
        repo = _huggingface_repo(url)
        result.update(
            {
                "acquisition": "huggingface_dataset",
                "requires_extra_dependency": "huggingface_hub",
                "automatic_download_ready": bool(env.get("HF_TOKEN")) or bool(repo),
                "next_command": (
                    f"python -m pip install huggingface_hub && huggingface-cli download --repo-type dataset {repo or '<repo>'} "
                    "--local-dir yolo/raw_downloads/<name>"
                ),
            }
        )
    elif "Zenodo" in provider or "zenodo.org/records/" in url:
        record_id = _zenodo_record_id(url)
        result.update(
            {
                "acquisition": "zenodo_record",
                "record_id": record_id,
                "automatic_download_ready": bool(record_id),
                "next_command": (
                    f"python yolo/scripts/source_audit.py --check-network # lists files for Zenodo record {record_id}"
                ),
            }
        )

    if check_network:
        result["network"] = _network_probe(result)

    if result.get("license_check_required"):
        result["automatic_download_ready"] = False
        result["license_note"] = "Review license/terms before downloading into the project workspace."

    return result


def _network_probe(source: dict[str, Any]) -> dict[str, Any]:
    url = str(source.get("url", ""))
    if source.get("acquisition") == "zenodo_record" and source.get("record_id"):
        return _zenodo_files(str(source["record_id"]))
    try:
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "smart-home-yolo-audit/1.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            return {"reachable": True, "status": response.status, "content_length": response.headers.get("content-length")}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {"reachable": False, "error": str(exc)}


def _zenodo_files(record_id: str) -> dict[str, Any]:
    api_url = f"https://zenodo.org/api/records/{record_id}"
    try:
        with urllib.request.urlopen(api_url, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return {"reachable": False, "error": str(exc)}
    files = [
        {
            "key": item.get("key"),
            "size": item.get("size"),
            "download": item.get("links", {}).get("self"),
        }
        for item in data.get("files", [])
    ]
    return {"reachable": True, "status": 200, "files": files}


def _huggingface_repo(url: str) -> str | None:
    match = re.search(r"huggingface\.co/datasets/([^/?#]+/[^/?#]+)", url)
    return match.group(1) if match else None


def _zenodo_record_id(url: str) -> str | None:
    match = re.search(r"zenodo\.org/records/(\d+)", url)
    return match.group(1) if match else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit smart-home YOLO dataset sources before downloading.")
    parser.add_argument("--manifest", default="yolo/data/dataset_sources.json")
    parser.add_argument("--check-network", action="store_true")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    report = audit_sources(Path(args.manifest), args.check_network)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
