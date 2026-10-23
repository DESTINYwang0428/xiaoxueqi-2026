# Smart Home Control Platform 智能家居控制平台

本项目是小学期软件组的智能家居平台交付版本，包含移动端 Web App、FastAPI 后端、SQLite 数据库、AI 识别接口、软硬件 HTTP 协议和局域网演示启动脚本。

## 快速启动

在项目根目录双击：

```text
一键局域网启动.bat
```

脚本会自动完成以下事情：

- 检查并创建 `.venv/` Python 虚拟环境。
- 安装后端依赖。
- 检查前端依赖。
- 启动 FastAPI 后端和 Vite 前端。
- 输出电脑本机地址和局域网手机访问地址。

常用访问地址：

```text
前端本机：http://127.0.0.1:5173
后端本机：http://127.0.0.1:8000
接口文档：http://127.0.0.1:8000/docs
```

手机访问时，使用脚本输出的局域网地址，例如：

```text
http://电脑局域网IP:5173
```

## 项目结构

```text
frontend/        React + Vite + TypeScript 前端
backend/         FastAPI 后端、SQLite 数据库、识别接口、硬件接口
docs/            产品手册、接口协议、用户手册、演示脚本
scripts/         局域网 IP 检测、端口清理等辅助脚本
tests/           项目测试
yolo/            YOLO 识别模型、训练或验证相关文件
项目背景/        课程任务要求、PPT、原始背景资料
```

## 当前核心功能

- 首页：家庭状态、摄像头画面、常用设备入口。
- 设备：灯、风扇、摄像头、空调、门窗等设备卡片和二级控制页。
- 安防：住户白名单管理、访客图片上传、人脸识别接口预留、消防栓/灭火器识别、无人机识别。
- 统计：日、周、月能耗统计和用电建议。
- 后端：设备状态、控制命令、命令 ack、图片上传、事件记录、历史查询。
- 硬件对接：优先使用 HTTP 接口完成摄像头图片传输和灯光开关控制。

## 重要文档

组内协作和验收材料以 `docs/` 目录为准：

- `docs/文档目录.md`：所有文档的入口和维护规则。
- `docs/软件组组内交付清单.md`：四人分工、交付内容、验收检查清单。
- `docs/项目产品手册.docx`：提交或答辩用产品手册 Word 版。
- `docs/项目产品手册.md`：产品手册 Markdown 源文件。
- `docs/智能家居平台软硬件接口协议.docx`：发给硬件组的接口协议 Word 版。
- `docs/软硬件接口协议.md`：接口协议 Markdown 源文件。
- `docs/用户操作手册.md`：页面和操作流程说明。
- `docs/演示脚本.md`：验收当天演示流程。
- `docs/APP打包说明.md`：后续封装 APK/WebView App 的说明。

## 硬件组优先对接接口

硬件组第一阶段只需要先跑通两条主链路：

1. 摄像头图片上传：

```http
POST /api/hardware/image
```

2. 灯光控制命令闭环：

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

建议交付源代码和文档时保留：

- `frontend/`
- `backend/`
- `docs/`
- `scripts/`
- `tests/`
- `yolo/`
- `项目背景/`
- `一键局域网启动.bat`
- `README.md`

不建议打包提交：

- `.venv/`
- `frontend/node_modules/`
- `frontend/dist/`
- `.pytest_cache/`
- `__pycache__/`
- 临时日志、无关截图和测试缓存。
