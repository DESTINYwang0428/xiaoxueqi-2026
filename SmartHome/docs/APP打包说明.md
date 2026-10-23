# Android APP 打包说明

更新日期：2026-07-08

## 1. 当前交付结论

当前软件组第一版交付以移动端 Web App 为主：

```text
http://电脑局域网IP:5173
```

手机和电脑在同一个 WiFi 下时，手机浏览器可以直接访问该地址完成演示。这个方式最稳定，也最适合当前软硬件联调。

当前根目录已保留：

```text
一键局域网启动.bat
```

当前根目录不再保留旧的 `一键打包APP.bat`。如果后续必须提交 APK，可以按本说明重新补充 Capacitor/Android 打包脚本。

## 2. 为什么第一版不强制打包 APK

- 本项目需要频繁和后端、硬件组联调，局域网 Web App 修改最快。
- Android APK 安装后不能访问电脑自己的 `127.0.0.1`，仍然需要电脑局域网 IP。
- 打包 APK 依赖 Android Studio、Android SDK、JDK、Gradle，验收现场不如 Web App 稳定。
- 课程第一阶段重点是软件平台、数据库、AI 识别和软硬件接口闭环。

## 3. 如果后续需要 APK

电脑需要准备：

- Android Studio。
- Android SDK。
- Java/JDK 17。
- Android Platform-Tools。

你之前提供过的 platform-tools 路径为：

```text
D:\platform-tools-latest-windows\platform-tools\adb.exe
```

如果恢复 APK 打包，建议让脚本优先使用：

```text
JDK: %LOCALAPPDATA%\SmartHomeAndroidBuild\jdk-17
Android SDK: %LOCALAPPDATA%\Android\Sdk
ADB: D:\platform-tools-latest-windows\platform-tools\adb.exe
```

## 4. APK 后端地址要求

APK 装到手机后，不能用：

```text
http://127.0.0.1:8000
```

必须使用电脑局域网 IP：

```text
http://电脑局域网IP:8000
```

后端必须以局域网方式启动：

```powershell
.\.venv\Scripts\python.exe -m uvicorn smart_home.app:app --app-dir backend --host 0.0.0.0 --port 8000
```

## 5. 推荐课堂演示方式

仍然推荐：

1. 双击 `一键局域网启动.bat`。
2. 电脑端打开 `http://127.0.0.1:5173`。
3. 手机端打开脚本窗口显示的 `http://电脑局域网IP:5173`。
4. 硬件端调用 `http://电脑局域网IP:8000`。

## 6. 常见问题

- 手机打不开页面：检查手机和电脑是否在同一个 WiFi。
- 后端接口无法访问：检查 Windows 防火墙是否允许 Python 访问网络。
- 前端页面能打开但数据不刷新：确认后端 `8000` 窗口仍在运行。
- 如果必须安装 APK：先保证 Web App 和后端局域网访问稳定，再恢复 Android 打包流程。
