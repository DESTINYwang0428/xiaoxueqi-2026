# APP 打包说明

更新日期：2026-07-09

## 1. 当前定位

第一版交付形态是移动端 Web App。它已经可以在电脑、手机浏览器和局域网中使用。验收优先推荐 Web App + 一键局域网启动，因为最稳定、最容易联调硬件。

## 2. 最稳定演示方式

```text
双击 一键局域网启动.bat
电脑访问 http://127.0.0.1:5173
手机同 WiFi 访问 http://电脑IP:5173
```

手机摄像头识别推荐安卓 USB 调试 + ADB reverse：

```text
adb reverse tcp:5173 tcp:5173
手机打开 http://127.0.0.1:5173
```

## 3. APK 封装路线

前端已经预留 Capacitor 相关脚本：

```json
{
  "app:sync": "npm run build && cap sync android",
  "app:open": "cap open android",
  "app:apk": "npm run app:sync && cd android && gradlew.bat assembleDebug"
}
```

如果电脑已经装好 Android Studio、JDK 17、Android SDK 和 Gradle，可在 `frontend/` 下尝试：

```powershell
npm run app:apk
```

生成位置通常为：

```text
frontend/android/app/build/outputs/apk/debug/app-debug.apk
```

## 4. 注意事项

- APK 只封装前端页面，不会自动把 FastAPI 后端一起打进手机。
- 如果 APK 要访问电脑后端，需要配置电脑局域网 IP，例如 `http://192.168.1.36:8000`。
- 摄像头权限在原生 WebView/APK 中通常比普通局域网 HTTP 更容易处理，但仍需要 Android 权限配置。
- 验收当天不建议把“能否成功打包 APK”作为主路径，除非提前完整测试过安装和后端连接。

## 5. 推荐策略

- 主演示：Web App + 局域网/USB ADB。
- 备用展示：如果 APK 已成功生成，可安装到手机展示界面。
- 不稳定时：回到浏览器 Web App，确保硬件联调、AI 识别、统计数据能顺利展示。
