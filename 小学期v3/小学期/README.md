# Smart Home Control Platform 智能家居控制平台

本项目是小学期软件组的智能家居平台交付版本，包含移动端 Web App、FastAPI 后端、SQLite 数据库、AI 识别、软硬件 HTTP 接口、局域网演示启动脚本和同步手册。

## 快速启动

在项目根目录双击：

```text
一键局域网启动.bat
```

脚本会自动完成：

- 检查并创建 `.venv` Python 虚拟环境。
- 安装后端依赖。
- 检查前端依赖；优先使用 `pnpm`，如果电脑没有安装 `pnpm`，会自动使用 Node.js 自带的 `npm`。
- 启动 FastAPI 后端和 Vite 前端。
- 输出电脑本机地址和局域网手机访问地址。
- 如果检测到 Android ADB，会自动建立 `adb reverse tcp:5173 tcp:5173`，方便手机通过 `http://127.0.0.1:5173` 调用摄像头。

组员电脑第一次运行前只需要准备：

- Python 3.10+，安装时勾选 `Add python.exe to PATH`。
- Node.js LTS，安装后自带 `npm`；不要求额外全局安装 `pnpm`。

常用访问地址：

```text
前端本机: http://127.0.0.1:5173
后端本机: http://127.0.0.1:8000
接口文档: http://127.0.0.1:8000/docs
```

手机同 WiFi 访问时，使用脚本输出的局域网地址，例如：

```text
http://电脑局域网IP:5173
```

注意：普通局域网 `http://电脑IP:5173` 适合查看页面和远程控制，但很多手机浏览器会禁止非 HTTPS 局域网页面调用摄像头。需要手机摄像头做人脸识别时，推荐安卓手机开启 USB 调试后使用脚本自动配置的 ADB 通道，在手机浏览器打开：

```text
http://127.0.0.1:5173
```

这个地址在手机端属于 localhost，浏览器允许摄像头权限。

## 演示账号

数据库已经准备一个用于演示统计数据的账号：

```text
账号: test
密码: 123456
```

该账号下已有 14 个默认设备和 2026 年全年 8760 条状态日志，用于日、周、月统计页面演示。如果某台电脑复制项目后统计页没有数据，可运行：

```text
一键修复test账号统计数据.bat
```

## 项目结构

```text
frontend/        React + Vite + TypeScript 前端，移动端 Web App 体验
backend/         FastAPI 后端、SQLite 数据库、识别接口、硬件接口
docs/            产品手册、接口协议、用户手册、演示脚本、交付清单
scripts/         局域网 IP 检测、端口清理等辅助脚本
tests/           后端和前端测试
yolo/            YOLO 模型、数据集、训练脚本、人脸样本与 embedding
项目背景/        课程任务要求、PPT、原始背景资料
```

## 当前核心功能

- 首页：家庭状态、房间摄像头卡片、常用设备入口。
- 设备：灯、风扇、空调、摄像头、门窗等设备卡片和二级控制页。
- 远程控制：GUI 下发灯光开关、亮度、风扇/空调等控制命令，后端保存命令状态。
- 安防：住户白名单管理、每位住户 5 张照片录入、手机摄像头连续识别人脸、通过/拒绝/询问门禁操作。
- AI 识别：消防栓/灭火器识别、无人机识别、人物/灯泡识别和事件记录。
- 统计：按日、周、月查询能耗、温度和设备使用情况。
- 硬件对接：HTTP 状态上报、摄像头图片上传、命令拉取、ack 确认。
- 兜底演示：没有硬件或模型不可用时，仍保留本地上传和演示闭环。

## 账号与数据隔离

- App 默认进入登录界面。
- 登录后前端会把当前用户保存在浏览器本地，并在业务请求中加入 `X-User-Id` 请求头。
- 后端按账号隔离 `members`、`devices`、`commands`、`events`、`recognition_results` 和统计状态数据。
- 同一账号下不允许重复添加同名住户；不同账号的数据互不影响。
- 硬件组接口保持兼容：硬件端不传 `X-User-Id` 时走默认账号数据。

## 手机摄像头与人脸识别

安防页“添加住户”要求上传正好 5 张住户照片；拍照入口可逐张追加，相册入口必须一次选择 5 张。后端保存样本并刷新 face embedding。

安防页“拍照识别”调用手机摄像头实时采集画面，连续提交到：

```http
POST /api/recognition/faces/identify
```

同一授权住户连续 8 帧置信度达到 75% 及以上后，前端才判定可入户。未检测到清晰人脸、低于阈值、候选人分差过小或没有白名单样本时，后端都默认拒绝。

## 重要文档

组内协作和验收材料以 `docs/` 目录为准：

- `docs/文档目录.md`：所有文档入口和维护规则。
- `docs/软件组组内交付清单.md`：四人分工、交付内容、验收检查清单。
- `docs/项目产品手册.docx`：可提交或答辩使用的产品手册 Word 版。
- `docs/项目产品手册.md`：产品手册 Markdown 源文件。
- `docs/智能家居平台软硬件接口协议.docx`：发给硬件组的接口协议 Word 版。
- `docs/软硬件接口协议.md`：接口协议 Markdown 源文件。
- `docs/用户操作手册.md`：页面和操作流程说明。
- `docs/演示脚本.md`：验收当天演示流程。
- `docs/APP打包说明.md`：后续封装 APK/WebView App 的说明。

## 硬件组优先对接接口

第一阶段只要先跑通两条主链路：

1. 摄像头图片上传：

```http
POST /api/hardware/image
```

2. 灯光控制闭环：

```http
POST /api/devices/light/commands
GET  /api/hardware/commands?device_id=arduino-uno-01
POST /api/hardware/ack
```

完整字段、示例请求和返回格式见：

```text
docs/智能家居平台软硬件接口协议.docx
docs/软硬件接口协议.md
```

## 交付注意事项

建议交付源码和文档时保留：

- `frontend/`
- `backend/`
- `docs/`
- `scripts/`
- `tests/`
- `yolo/`
- `项目背景/`
- `一键局域网启动.bat`
- `一键修复test账号统计数据.bat`
- `fix_test_account_stats.py`
- `README.md`

不建议打包提交：

- `.venv/`
- `frontend/node_modules/`
- `frontend/dist/`
- `.pytest_cache/`
- `__pycache__/`
- 临时日志、无关截图和缓存文件。
