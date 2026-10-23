import json
from pathlib import Path


def test_lan_start_script_exists_and_starts_both_services():
    script = Path("一键局域网启动.bat")

    assert script.exists()
    content = script.read_text(encoding="utf-8")
    assert "Smart Home LAN Starter" in content
    assert "smart_home.app:app" in content
    assert "--app-dir backend" in content
    assert "--host 0.0.0.0" in content
    assert "--port 8000" in content
    assert "dev:lan" in content
    assert "http://127.0.0.1:5173" in content
    assert "backend\\requirements.txt" in content
    assert ":wait_for_url" in content
    assert "Invoke-WebRequest" in content
    assert "Keep the two terminal windows open while presenting" in content


def test_lan_start_script_uses_windows_line_endings():
    script = Path("一键局域网启动.bat")
    data = script.read_bytes()

    assert b"\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n")


def test_lan_start_script_does_not_require_global_pnpm_or_machine_paths():
    content = Path("一键局域网启动.bat").read_text(encoding="utf-8")

    assert "C:\\Users\\MSN\\.cache" not in content
    assert "codex-runtimes" not in content
    assert "pnpm.cmd not found" not in content
    assert "FRONTEND_PM=pnpm" in content
    assert "FRONTEND_PM=npm" in content
    assert "npm install" in content
    assert "npm run dev:lan" in content


def test_frontend_package_scripts_do_not_force_pnpm():
    package = json.loads(Path("frontend/package.json").read_text(encoding="utf-8"))
    scripts = package["scripts"]

    assert "pnpm" not in scripts["app:sync"]
    assert "pnpm" not in scripts["app:apk"]
