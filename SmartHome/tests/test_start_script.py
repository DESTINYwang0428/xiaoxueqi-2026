from pathlib import Path


def test_one_click_start_script_exists_and_starts_both_services():
    script = Path("一键启动.bat")

    assert script.exists()
    content = script.read_text(encoding="utf-8")
    assert "Smart Home Control Platform 一键启动" in content
    assert "smart_home.app:app" in content
    assert "--app-dir backend" in content
    assert "--host 127.0.0.1" in content
    assert "--port 8000" in content
    assert "pnpm.cmd" in content
    assert "--dir \"%ROOT%frontend\" dev" in content
    assert "http://127.0.0.1:5173" in content
    assert "backend\\requirements.txt" in content
    assert ":wait_for_url" in content
    assert "等待后端服务就绪" in content
    assert "等待前端页面就绪" in content
    assert "Invoke-WebRequest" in content
    assert "请保留新打开的后端/前端窗口" in content


def test_one_click_start_script_uses_windows_line_endings():
    script = Path("一键启动.bat")
    data = script.read_bytes()

    assert b"\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n")
