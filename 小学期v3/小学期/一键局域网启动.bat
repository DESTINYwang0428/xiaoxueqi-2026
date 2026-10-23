@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion

set "ROOT=%~dp0"
set "FRONTEND=%ROOT%frontend"
set "BACKEND=%ROOT%backend"
set "PY=%ROOT%.venv\Scripts\python.exe"
set "IP_SCRIPT=%ROOT%scripts\detect_lan_ip.ps1"
set "STOP_PORT_SCRIPT=%ROOT%scripts\stop_port.ps1"
set "FRONTEND_PM="
set "LOCAL_IP="
set "ADB="
set "PHONE_USB_URL=http://127.0.0.1:5173"

cd /d "%ROOT%"

echo.
echo ==========================================
echo   Smart Home LAN Starter
echo ==========================================
echo.

if not exist "%BACKEND%\requirements.txt" (
  echo [ERROR] backend\requirements.txt not found.
  goto fail
)

if not exist "%FRONTEND%\package.json" (
  echo [ERROR] frontend\package.json not found.
  goto fail
)

if exist "%IP_SCRIPT%" (
  for /f "usebackq delims=" %%I in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%IP_SCRIPT%" 2^>nul`) do set "LOCAL_IP=%%I"
)
if not defined LOCAL_IP set "LOCAL_IP=127.0.0.1"

set "BACKEND_LOCAL=http://127.0.0.1:8000"
set "FRONTEND_LOCAL=http://127.0.0.1:5173"
set "FRONTEND_LAN=http://%LOCAL_IP%:5173"
set "BACKEND_LAN=http://%LOCAL_IP%:8000"

echo [INFO] LAN IP: %LOCAL_IP%
echo [INFO] Phone URL: %FRONTEND_LAN%
echo.

if not exist "%PY%" (
  echo [1/6] Creating Python virtual environment...
  py -3 -m venv "%ROOT%.venv" 2>nul
  if errorlevel 1 (
    python -m venv "%ROOT%.venv" 2>nul
  )
  if errorlevel 1 (
    echo [ERROR] Python 3 not found.
    echo        Please install Python 3.10+ and enable "Add python.exe to PATH", then run this script again.
    goto fail
  )
) else (
  echo [1/6] Python virtual environment exists.
)

"%PY%" -c "import fastapi, uvicorn, multipart, ultralytics, cv2; assert hasattr(cv2, 'CascadeClassifier')" >nul 2>nul
if errorlevel 1 (
  echo [2/6] Installing backend dependencies...
  "%PY%" -m pip install -r "%BACKEND%\requirements.txt"
  if errorlevel 1 goto fail
) else (
  echo [2/6] Backend dependencies are ready.
)

if exist "%BACKEND%\requirements-face.txt" (
  "%PY%" -c "import insightface, onnxruntime" >nul 2>nul
  if errorlevel 1 (
    echo      Installing face recognition dependencies...
    "%PY%" -m pip install -r "%BACKEND%\requirements-face.txt"
    if errorlevel 1 (
      echo [WARN] Face recognition dependencies failed to install. The app will start, but image face recognition may use fallback mode.
    )
  ) else (
    echo      Face recognition dependencies are ready.
  )
)

if exist "D:\platform-tools-latest-windows\platform-tools\adb.exe" set "ADB=D:\platform-tools-latest-windows\platform-tools\adb.exe"
if not defined ADB if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if not defined ADB (
  for /f "delims=" %%A in ('where adb.exe 2^>nul') do if not defined ADB set "ADB=%%A"
)

where pnpm >nul 2>nul
if not errorlevel 1 set "FRONTEND_PM=pnpm"
if not defined FRONTEND_PM (
  where npm >nul 2>nul
  if not errorlevel 1 set "FRONTEND_PM=npm"
)

if not defined FRONTEND_PM (
  echo [ERROR] Node.js/npm not found.
  echo        Please install Node.js LTS from https://nodejs.org/ and run this script again.
  goto fail
)
echo [INFO] Frontend package manager: %FRONTEND_PM%

if not exist "%FRONTEND%\node_modules" (
  echo [3/6] Installing frontend dependencies...
  if "%FRONTEND_PM%"=="pnpm" (
    call pnpm --dir "%FRONTEND%" install
    if errorlevel 1 goto fail
  ) else (
    pushd "%FRONTEND%"
    call npm install
    set "INSTALL_CODE=!errorlevel!"
    popd
    if not "!INSTALL_CODE!"=="0" goto fail
  )
) else (
  echo [3/6] Frontend dependencies are ready.
)

echo [4/6] Restarting backend on 0.0.0.0:8000...
call :stop_port 8000
start "SmartHome Backend LAN" /D "%ROOT%" cmd /k ""%PY%" -m uvicorn smart_home.app:app --app-dir backend --host 0.0.0.0 --port 8000"

echo      Waiting for backend...
call :wait_for_url "%BACKEND_LOCAL%/api/health" "backend" 40
if errorlevel 1 goto fail

echo [5/6] Restarting frontend on 0.0.0.0:5173...
call :stop_port 5173
if "%FRONTEND_PM%"=="pnpm" (
  start "SmartHome Frontend LAN" /D "%FRONTEND%" cmd /k "pnpm dev:lan"
) else (
  start "SmartHome Frontend LAN" /D "%FRONTEND%" cmd /k "npm run dev:lan"
)

echo      Waiting for frontend...
call :wait_for_url "%FRONTEND_LOCAL%" "frontend" 60
if errorlevel 1 goto fail

echo [6/6] Opening local browser...
start "" "%FRONTEND_LOCAL%"

echo.
echo [INFO] Android phone camera mode:
if defined ADB (
  "%ADB%" start-server >nul 2>nul
  "%ADB%" reverse tcp:5173 tcp:5173 >nul 2>nul
  if errorlevel 1 (
    echo   ADB found, but no USB-debugging Android phone is connected.
    echo   Connect the phone, enable USB debugging, then run:
    echo     "%ADB%" reverse tcp:5173 tcp:5173
  ) else (
    echo   USB reverse ready. Open this on the phone:
    echo     %PHONE_USB_URL%
    echo   This uses phone localhost, so camera access is supported.
  )
) else (
  echo   ADB not found. For phone camera access over Android USB, install platform-tools and run:
  echo     adb reverse tcp:5173 tcp:5173
  echo   Then open %PHONE_USB_URL% on the phone.
)

echo.
echo ==========================================
echo   LAN access is ready
echo ==========================================
echo.
echo Computer:
echo   %FRONTEND_LOCAL%
echo.
echo Phone / tablet on same WiFi:
echo   %FRONTEND_LAN%
echo   Note: WiFi HTTP mode is fine for viewing/control, but many mobile browsers block camera on non-HTTPS LAN URLs.
echo.
echo Android phone camera URL with USB debugging:
echo   %PHONE_USB_URL%
echo.
echo Backend API:
echo   %BACKEND_LAN%
echo.
echo Keep the two terminal windows open while presenting.
echo If the phone cannot open it, allow Node.js/Python through Windows Firewall.
echo.
pause
exit /b 0

:url_ready
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { (Invoke-WebRequest -UseBasicParsing '%~1' -TimeoutSec 2) | Out-Null; exit 0 } catch { exit 1 }" >nul 2>nul
exit /b %errorlevel%

:stop_port
if exist "%STOP_PORT_SCRIPT%" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%STOP_PORT_SCRIPT%" -Port %~1 >nul 2>nul
)
exit /b 0

:wait_for_url
set "WAIT_URL=%~1"
set "WAIT_NAME=%~2"
set /a WAIT_MAX=%~3
set /a WAIT_COUNT=0

:wait_loop
call :url_ready "%WAIT_URL%"
if not errorlevel 1 (
  echo.
  echo      %WAIT_NAME% ready: %WAIT_URL%
  exit /b 0
)

set /a WAIT_COUNT+=1
if !WAIT_COUNT! GEQ !WAIT_MAX! (
  echo.
  echo [ERROR] Timed out waiting for %WAIT_NAME%: %WAIT_URL%
  exit /b 1
)

<nul set /p "=."
timeout /t 1 /nobreak >nul
goto wait_loop

:fail
echo.
echo Startup failed. Check the messages above.
echo.
pause
exit /b 1
