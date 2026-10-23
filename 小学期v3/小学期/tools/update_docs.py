from __future__ import annotations

from pathlib import Path
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
YOLO = ROOT / "yolo"


README = """# Smart Home Control Platform 智能家居控制平台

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
"""


DOC_INDEX = """# 智能家居平台文档目录

更新日期：2026-07-09

本文档是 `docs/` 目录的索引。根目录 `README.md` 是项目总入口；本文件用于组内快速找到手册、接口协议和验收材料。

## 项目入口

| 文件 | 用途 | 主要读者 |
| --- | --- | --- |
| `../README.md` | 项目说明、快速启动、账号、目录结构、交付提示 | 全体成员 |
| `文档目录.md` | 文档索引和维护规则 | 软件组成员 |

## 必读文档

| 文档 | 用途 | 主要读者 |
| --- | --- | --- |
| `项目产品手册.md` | 产品定位、功能、架构、数据库、AI、演示路径 | 软件组、答辩成员 |
| `项目产品手册.docx` | Word 版产品手册，适合提交、打印或发给老师 | 老师、答辩成员 |
| `软件组组内交付清单.md` | 四人分工、当前完成度、最终交付内容和验收检查 | 软件组成员 |
| `软硬件接口协议.md` | HTTP 接口 Markdown 版，便于开发时搜索和复制 | 软件组、硬件组 |
| `智能家居平台软硬件接口协议.docx` | Word 版接口协议，适合发给硬件组和联调验收 | 硬件组、联调人员 |

## 操作与演示文档

| 文档 | 用途 |
| --- | --- |
| `用户操作手册.md` | 前端各页面使用方式，包含登录、住户、人脸、识别、统计和设备控制 |
| `演示脚本.md` | 验收当天固定演示流程，包含无硬件兜底方案 |
| `APP打包说明.md` | Web App 封装 APK / WebView App 的路线和限制说明 |

## 模型与识别文档

| 文档 | 用途 |
| --- | --- |
| `../yolo/README.md` | YOLO 数据集、权重、训练脚本、人脸样本目录说明 |
| `../yolo/xiaofangshuanAndMiehuoqi/效果说明.txt` | 消防栓/灭火器与无人机模型效果摘要 |

## 文档维护规则

- 项目总入口只维护 `README.md`。
- 产品级说明优先更新 `项目产品手册.md`，需要提交时同步生成 `项目产品手册.docx`。
- 接口字段变更必须同步更新 `软硬件接口协议.md` 和 `智能家居平台软硬件接口协议.docx`。
- 页面流程变化同步更新 `用户操作手册.md` 和 `演示脚本.md`。
- 组内分工和交付状态同步更新 `软件组组内交付清单.md`。
- 模型权重、数据集、识别阈值变化同步更新 `../yolo/README.md`。
- 不再维护临时聊天记录、阶段性草稿、重复 PDF、无关截图作为正式文档。

## 建议发给组员的文件

- `README.md`
- `docs/文档目录.md`
- `docs/软件组组内交付清单.md`
- `docs/项目产品手册.docx`
- `docs/智能家居平台软硬件接口协议.docx`
- `docs/演示脚本.md`
- `docs/用户操作手册.md`
- `yolo/README.md`
"""


PRODUCT_MANUAL = """# Smart Home Control Platform 智能家居控制平台产品手册

版本：v2.1  
更新日期：2026-07-09  
负责小组：软件组

## 1. 产品概述

Smart Home Control Platform 是面向小学期验收和软硬件联调的智能家居控制平台。软件组负责移动端 Web App、后端服务、数据库、AI 识别、接口协议和演示闭环；硬件组负责 Arduino 侧传感器、摄像头、LED 灯和执行器。

平台目标不是只做静态 UI，而是实现“界面操作、后端记录、数据库落表、硬件拉取、硬件确认、AI 事件记录”的完整闭环。

核心能力包括：

- 移动端 Web App：首页、设备、安防、统计四个主页面。
- 后端服务：FastAPI 提供前端接口、硬件接口和识别接口。
- 数据库：SQLite 保存账号、住户、设备、状态日志、命令、事件、识别结果。
- AI 识别：YOLO 检测无人机、消防栓/灭火器、人物、灯泡；人脸识别保留白名单 embedding 流程。
- 软硬件协同：硬件通过 HTTP 上传状态和图片，轮询控制命令并 ack 确认。
- 演示兜底：没有硬件时可使用本地上传、模拟数据和测试账号完成演示。

## 2. 产品目标

## 2.1 课程要求目标

- 授权人员管理：添加、删除、查看住户白名单。
- 设备状态面板：展示温度、门、窗、灯、风扇/空调、摄像头在线状态。
- 远程控制：GUI 控制灯、风扇、空调开关和灯光亮度。
- 摄像头识别：支持图片上传和摄像头画面识别。
- 摄像头灯泡联动：识别到灯泡后自动生成开灯命令。
- 历史查询与统计：按日、周、月展示能耗和历史状态。
- 软硬件接口：HTTP 完成状态上传、图片上传、命令拉取和 ack。

## 2.2 增强目标

- 离家模式：一键关闭灯/空调，发现异常时记录告警。
- 回家模式：授权人脸通过后开门、开灯，温度高时开风扇。
- 能耗统计：展示日、周、月用电量、设备运行时长和节能建议。
- 设备离线提示：硬件长时间不上报时可显示离线。
- 命令状态追踪：`pending -> sent -> acked/failed`，避免“点了没反应”。
- 市场痛点强化：门禁可追溯、摄像头识别可联动、数据可统计、接口可联调。

## 3. 目标用户与痛点

| 用户 | 需求 | 平台解决方式 |
| --- | --- | --- |
| 家庭住户 | 查看家庭状态、远程控制设备、管理门禁安全 | 首页状态、设备控制、安防中心、统计页 |
| 验收老师 | 看到完整系统、创新功能和联调闭环 | 固定演示路径、接口协议、数据库记录 |
| 硬件组 | 清晰接口完成摄像头上传和灯控 | Word 版软硬件接口协议、HTTP 示例 |
| 软件组成员 | 分工明确、文档清楚、可复现运行 | 交付清单、一键启动、测试账号 |

常见痛点：

- 智能设备分散，状态不可视。
- 控制命令没有执行反馈。
- 摄像头只采集画面，不能联动自动化。
- 门禁识别无记录，无法追溯。
- 数据统计容易停留在假数据，无法切换日期。
- 软硬件字段不统一，联调沟通成本高。

## 4. 系统架构

```text
移动端 Web App
    |
    | HTTP API
    v
FastAPI 后端
    |
    | SQLite
    v
本地数据库
    |
    | 图片、权重、样本
    v
YOLO / 人脸识别工作区

硬件端 Arduino / 摄像头 / LED 灯
    |
    | HTTP 状态上报、图片上传、命令拉取、ack
    v
FastAPI 后端
```

## 4.1 技术选型

| 模块 | 技术 | 说明 |
| --- | --- | --- |
| 前端 | React + Vite + TypeScript | 移动端优先 Web App |
| 后端 | Python FastAPI | 提供前端、硬件和识别接口 |
| 数据库 | SQLite | 轻量、可随项目复制、方便验收 |
| AI 识别 | YOLO + OpenCV/embedding | 消防栓/灭火器、无人机、人脸白名单 |
| 硬件接口 | HTTP | 状态、图片、命令、ack 四条主链路 |
| 启动方式 | `.bat` 一键启动 | 适配组员电脑和局域网演示 |

## 4.2 硬件范围

根据课程任务 PPT，硬件侧以 Arduino Uno R3 为核心，涉及：

- Arduino Uno R3。
- RFID 射频模块。
- 监控摄像头模块。
- 电动控制模块。
- 语音模块。
- 温湿度模块。
- 烟雾传感器模块。
- 风扇。
- LED 灯。

软件组不负责硬件接线，但负责这些模块的数据接入、状态展示、命令协议和演示闭环。

## 5. 功能说明

## 5.1 首页

首页展示家庭当前状态：

- Hi，安 / 欢迎回家。
- 房间摄像头卡片，可切换不同房间。
- 当前温度、门、窗、空气质量等状态。
- 常用设备入口，使用真实设备图片风格。
- 底部导航：首页、设备、安防、统计。

## 5.2 设备控制

设备页展示全部设备卡片，并进入各设备二级界面：

- 客厅灯：开关、亮度、色温/色彩、定时设置、命令状态。
- 风扇：开关、档位、定时。
- 空调：开关、温度、模式。
- 摄像头：在线状态、房间位置。
- 门窗：开关状态、告警状态。

控制不是只修改前端 UI。前端会调用后端创建命令，后端写入 `commands` 表，硬件轮询 `/api/hardware/commands` 获取命令并通过 `/api/hardware/ack` 确认。

## 5.3 安防中心

安防页按照真实门禁流程设计：

- 摄像头画面区域：手机可调用摄像头，非 HTTPS 局域网环境下可使用图片上传兜底。
- 门禁操作：通过、拒绝、询问三个按钮。
- 添加住户：要求上传正好 5 张人脸照片，包含姓名、性别、手机号、授权状态等信息。
- 信息管理：查看、删除当前账号下的住户信息和照片。
- 拍照识别：调用手机摄像头连续识别，连续 8 帧高置信度才通过。
- 消防栓/灭火器识别：上传图片调用 YOLO。
- 无人机识别：上传图片调用 YOLO。

人脸识别当前采用默认拒绝策略：没有清晰人脸、低于 75% 阈值、候选人分差过小或无白名单样本，均拒绝入户。

## 5.4 数据统计

统计页从 SQLite 的 `status_logs` 聚合真实数据，而不是前端写死：

- 日视图：按小时展示能耗和温度。
- 周视图：按星期展示能耗。
- 月视图：按日期展示能耗。
- Usage tips：展示用电较多设备和节能建议。
- 演示账号 `test / 123456` 已有 2026 全年状态数据，日期切换会返回不同结果。

## 5.5 AI 识别

当前支持：

| label | 中文含义 | 来源 |
| --- | --- | --- |
| `person` | 人物 | YOLO / 兜底 |
| `drone` | 无人机 | 自训练 YOLO |
| `fire_extinguisher` | 灭火器/消防器材 | 自训练 YOLO |
| `fire_hydrant` | 消防栓 | COCO 兜底映射 + 自训练增强 |
| `light_bulb` | 灯泡 | 演示联动 |

最新权重优先级：

```text
yolo/runs/smart-home-objects-v5/weights/best.pt
yolo/runs/smart-home-objects-v4/weights/best.pt
yolo/runs/smart-home-objects-v3/weights/best.pt
yolo/runs/smart-home-objects-v2/weights/best.pt
yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt
```

## 6. 数据库设计

数据库文件：

```text
backend/data/smart_home.db
```

核心表：

| 表名 | 作用 |
| --- | --- |
| `users` | App 登录账号 |
| `members` | 住户白名单和授权信息 |
| `devices` | 设备基础信息和当前状态 |
| `status_logs` | 温度、灯、门窗、风扇等历史状态 |
| `commands` | 控制命令生命周期 |
| `events` | 安防、识别、自动化事件 |
| `recognition_results` | 图片和人脸识别结果 |
| `automation_rules` | 自动化规则开关 |

账号隔离设计：

- `users` 是登录账号表。
- 账号侧数据均带 `user_id`。
- 前端登录后通过 `X-User-Id` 请求头访问后端。
- 同一账号下住户姓名唯一，防止重复白名单。
- 硬件接口不强制传账号头，默认走兼容账号。

## 7. 软硬件协同

硬件组第一阶段只需重点实现两条链路：

## 7.1 摄像头画面传输

```http
POST /api/hardware/image
Content-Type: multipart/form-data
```

字段：

- `device_id`
- `camera_id`
- `image`

后端负责保存图片、调用识别、写入事件和识别结果。

## 7.2 灯的开关控制

前端创建命令：

```http
POST /api/devices/light/commands
```

硬件拉取命令：

```http
GET /api/hardware/commands?device_id=arduino-uno-01
```

硬件确认命令：

```http
POST /api/hardware/ack
```

命令状态流转：

```text
pending -> sent -> acked
pending -> sent -> failed
```

## 8. 启动与运行

推荐方式：

```text
双击 一键局域网启动.bat
```

脚本会自动：

- 创建 `.venv`。
- 安装后端依赖。
- 检查前端依赖，自动选择 `pnpm` 或 `npm`。
- 启动后端 `0.0.0.0:8000`。
- 启动前端 `0.0.0.0:5173`。
- 显示局域网访问地址。
- 尝试配置 Android ADB reverse，支持手机摄像头。

演示账号：

```text
账号: test
密码: 123456
```

## 9. 验收演示路径

1. 登录 `test / 123456`。
2. 首页查看家庭状态和房间摄像头卡片。
3. 进入设备页，开关客厅灯并调节亮度。
4. 展示命令创建、硬件拉取、ack 的接口闭环。
5. 进入安防页，添加住户并上传 5 张照片。
6. 使用手机摄像头进行连续人脸识别。
7. 上传消防栓/灭火器图片和无人机图片，展示 YOLO 识别结果。
8. 进入统计页，切换日、周、月和不同日期。
9. 展示事件记录、识别结果和数据库表。

## 10. 交付物

- 前端源码：`frontend/`
- 后端源码：`backend/`
- 数据库与修复脚本：`backend/data/smart_home.db`、`fix_test_account_stats.py`
- 文档：`docs/`
- 模型与训练脚本：`yolo/`
- 一键启动：`一键局域网启动.bat`
- 项目说明：`README.md`
"""


INTERFACE_DOC = """# 智能家居平台软硬件接口协议

版本：v2.1  
更新日期：2026-07-09  
适用对象：软件组、硬件组、联调验收人员

## 1. 协议目标

本协议用于硬件组和软件组联调。硬件组第一阶段重点实现两件事：

1. 摄像头画面传输：硬件把摄像头图片上传给后端。
2. 灯的开关控制：GUI 下发开灯/关灯/亮度命令，硬件拉取并确认。

其他温度、门窗、风扇、空调、烟雾等字段已经预留，可按设备进度逐步接入。

## 2. 服务地址

本机访问：

```text
http://127.0.0.1:8000
```

局域网访问：

```text
http://电脑局域网IP:8000
```

运行 `一键局域网启动.bat` 后，窗口会显示类似：

```text
Backend API:
  http://192.168.1.36:8000
```

硬件组联调时以该地址为准。

## 3. 基本约定

## 3.1 默认硬件 ID

```text
arduino-uno-01
```

多设备可扩展：

```text
arduino-uno-02
esp32-cam-01
```

## 3.2 时间格式

```text
YYYY-MM-DD HH:mm:ss
```

示例：

```text
2026-07-09 15:30:00
```

硬件不方便生成时间时，可以不传 `timestamp`，后端使用服务器当前时间。

## 3.3 账号隔离请求头

前端登录后会携带：

```http
X-User-Id: user-xxxx
```

硬件组第一版可以不传该请求头，后端会使用默认账号，保证旧接口兼容。若后续多账号联调，软件组会提供对应 `user_id`。

## 3.4 返回格式

成功返回一般包含：

```json
{
  "ok": true
}
```

错误返回一般由 FastAPI 返回：

```json
{
  "detail": "error message"
}
```

## 4. 硬件上传状态

用于硬件主动上报温度、灯、门窗、风扇等状态。建议每 2-5 秒上报一次。

```http
POST /api/hardware/status
Content-Type: application/json
```

请求示例：

```json
{
  "device_id": "arduino-uno-01",
  "temperature": 28.5,
  "light": "off",
  "light_brightness": 65,
  "door": "closed",
  "window": "open",
  "fan": "off",
  "timestamp": "2026-07-09 15:30:00"
}
```

字段说明：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `device_id` | string | 是 | 硬件主控 ID，默认 `arduino-uno-01` |
| `temperature` | number | 是 | 温度，单位摄氏度 |
| `light` | string | 是 | 灯状态：`on` / `off` |
| `light_brightness` | number | 是 | 亮度：0-100 |
| `door` | string | 是 | 门状态：`open` / `closed` |
| `window` | string | 是 | 窗状态：`open` / `closed` |
| `fan` | string | 是 | 风扇状态：`on` / `off` |
| `timestamp` | string/null | 否 | 不传则后端使用当前时间 |

成功返回：

```json
{
  "ok": true,
  "offline": false,
  "latest": {
    "device_id": "arduino-uno-01",
    "temperature": 28.5,
    "light": "off",
    "light_brightness": 65,
    "door": "closed",
    "window": "open",
    "fan": "off",
    "timestamp": "2026-07-09 15:30:00"
  },
  "automation_events": []
}
```

## 5. 硬件上传摄像头图片

这是摄像头画面传输的主接口。

```http
POST /api/hardware/image
Content-Type: multipart/form-data
```

表单字段：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `device_id` | string | 是 | 硬件主控 ID，例如 `arduino-uno-01` |
| `camera_id` | string | 是 | 摄像头 ID，例如 `living-room-camera` |
| `image` | file | 是 | jpg/png/webp 图片文件 |

返回示例：

```json
{
  "ok": true,
  "recognition_mode": "yolo",
  "image_path": "backend/uploads/xxx.jpg",
  "recognitions": [
    {
      "id": "rec-001",
      "kind": "object",
      "label": "drone",
      "confidence": 0.92,
      "camera_id": "living-room-camera",
      "image_path": "backend/uploads/xxx.jpg",
      "created_at": "2026-07-09 15:31:00"
    }
  ],
  "automation_triggered": false
}
```

当前支持识别：

| label | 中文说明 |
| --- | --- |
| `person` | 人物 |
| `drone` | 无人机 |
| `fire_extinguisher` | 灭火器/消防器材 |
| `fire_hydrant` | 消防栓 |
| `light_bulb` | 灯泡 |

Windows curl 示例：

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/hardware/image" `
  -F "device_id=arduino-uno-01" `
  -F "camera_id=living-room-camera" `
  -F "image=@C:\\Users\\MSN\\Desktop\\test.jpg"
```

Python 示例：

```python
import requests

url = "http://127.0.0.1:8000/api/hardware/image"
files = {"image": open("test.jpg", "rb")}
data = {"device_id": "arduino-uno-01", "camera_id": "living-room-camera"}
print(requests.post(url, data=data, files=files).json())
```

## 6. GUI 创建控制命令

前端控制灯、风扇、空调、门锁等设备时调用。硬件通常不需要主动调用该接口，但需要理解命令字段。

```http
POST /api/devices/{device_id}/commands
Content-Type: application/json
```

灯光开灯示例：

```http
POST /api/devices/light/commands
```

```json
{
  "device": "light",
  "action": "on",
  "value": 100,
  "reason": "remote_control"
}
```

关灯示例：

```json
{
  "device": "light",
  "action": "off",
  "value": 0,
  "reason": "remote_control"
}
```

返回示例：

```json
{
  "command_id": "cmd-001",
  "hardware_id": "arduino-uno-01",
  "device": "light",
  "action": "on",
  "value": 100,
  "reason": "remote_control",
  "status": "pending",
  "message": "",
  "created_at": "2026-07-09 15:31:00"
}
```

## 7. 硬件拉取控制命令

硬件定时轮询该接口，获取尚未执行的命令。建议 0.5-2 秒轮询一次。

```http
GET /api/hardware/commands?device_id=arduino-uno-01
```

返回示例：

```json
[
  {
    "command_id": "cmd-001",
    "hardware_id": "arduino-uno-01",
    "device": "light",
    "action": "on",
    "value": 100,
    "reason": "remote_control",
    "status": "sent",
    "created_at": "2026-07-09 15:31:00"
  }
]
```

字段说明：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `command_id` | string | 命令唯一 ID，ack 时必须原样传回 |
| `hardware_id` | string | 目标硬件 ID |
| `device` | string | 设备类型，如 `light`、`fan`、`ac`、`door` |
| `action` | string | 动作，如 `on`、`off`、`open`、`close` |
| `value` | number/null | 亮度或档位，灯光亮度为 0-100 |
| `reason` | string | 命令来源：远程控制或自动化 |
| `status` | string | 后端返回时通常已从 `pending` 改为 `sent` |
| `created_at` | string | 创建时间 |

硬件执行建议：

- `device=light action=on value=100`：打开 LED，亮度 100%。
- `device=light action=off value=0`：关闭 LED。
- `device=fan action=on/off`：控制风扇。
- `device=door action=open/close`：控制门锁或舵机。

## 8. 硬件确认命令

硬件执行命令后必须调用 ack 接口，否则前端会认为命令没有完成。

```http
POST /api/hardware/ack
Content-Type: application/json
```

成功执行：

```json
{
  "command_id": "cmd-001",
  "status": "acked",
  "message": "light turned on"
}
```

执行失败：

```json
{
  "command_id": "cmd-001",
  "status": "failed",
  "message": "relay timeout"
}
```

返回示例：

```json
{
  "command_id": "cmd-001",
  "device": "light",
  "action": "on",
  "value": 100,
  "status": "acked",
  "message": "light turned on"
}
```

## 9. 前端常用接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/dashboard/summary` | 首页总览 |
| GET | `/api/devices` | 设备列表 |
| POST | `/api/devices` | 新增设备 |
| DELETE | `/api/devices/{device_id}` | 删除设备 |
| POST | `/api/devices/{device_id}/commands` | 创建控制命令 |
| GET | `/api/events` | 事件记录 |
| GET | `/api/history?metric=temperature&from=...&to=...` | 历史曲线 |
| GET | `/api/stats/summary?range=day&date=2026-07-09` | 统计数据 |
| GET | `/api/members` | 住户列表 |
| POST | `/api/members` | 新增住户基础信息 |
| DELETE | `/api/members/{member_id}` | 删除住户 |
| POST | `/api/auth/register` | 注册 |
| POST | `/api/auth/login` | 登录 |
| POST | `/api/profile` | 更新个人资料 |
| POST | `/api/recognition/faces/enroll` | 住户人脸录入 |
| POST | `/api/recognition/faces/identify` | 人脸识别 |
| POST | `/api/recognition/analyze-image` | 图片识别 |
| GET | `/api/recognition/capabilities` | 识别能力 |
| GET | `/api/yolo/workspace/status` | YOLO 工作区状态 |

## 10. 人脸识别接口

## 10.1 录入住户人脸

```http
POST /api/recognition/faces/enroll
Content-Type: multipart/form-data
```

字段：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `name` | string | 是 | 姓名 |
| `role` | string | 否 | 角色，默认成员 |
| `gender` | string | 否 | 性别 |
| `phone` | string | 否 | 手机号 |
| `authorized` | bool | 否 | 是否授权入户 |
| `face_token` | string | 否 | 自定义人脸标识 |
| `camera_id` | string | 否 | 摄像头 ID |
| `images` | file[] | 是 | 正好或至少 5 张照片，前端限制为 5 张 |

同一账号下不允许重复住户姓名和重复 `face_token`。

## 10.2 识别人脸

```http
POST /api/recognition/faces/identify
Content-Type: multipart/form-data
```

字段：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `camera_id` | string | 否 | 默认 `door-camera` |
| `image` | file | 是 | 摄像头截帧图片 |

返回示例：

```json
{
  "authorized": true,
  "member": {
    "id": "member-001",
    "name": "安",
    "authorized": true,
    "phone": "13800138000"
  },
  "match": {
    "label": "安",
    "confidence": 0.82,
    "face_token": "face-token",
    "reason": "matched"
  }
}
```

前端策略：

- 单帧通过不等于开门。
- 置信度阈值为 75%。
- 同一住户连续 8 帧高置信度才显示通过。
- 识别失败原因会在 `match.reason` 返回，如 `no_face_detected`、`below_threshold`、`ambiguous_match`、`no_registered_faces`。

## 11. 统计接口

```http
GET /api/stats/summary?range=day&date=2026-07-09
GET /api/stats/summary?range=week&date=2026-W28
GET /api/stats/summary?range=month&date=2026-07
```

返回字段：

```json
{
  "range": "month",
  "selected_date": "2026-07",
  "energy_today_kwh": 96.4,
  "energy_points": [
    {"label": "01", "value": 3.2}
  ],
  "temperature_points": [
    {"label": "01", "value": 27.1}
  ],
  "usage": [
    {"device": "客厅灯", "hours": 5.2, "saving_kwh": 7.9}
  ]
}
```

演示账号 `test / 123456` 已写入 2026 全年数据。如果复制项目后统计为空，运行根目录 `一键修复test账号统计数据.bat`。

## 12. 联调建议

1. 软件组先启动后端和前端。
2. 硬件组调用 `/api/health` 确认服务可达。
3. 硬件组调用 `/api/hardware/status` 上报一次状态，前端首页应变化。
4. 前端点击开灯，硬件调用 `/api/hardware/commands` 拉取命令。
5. 硬件执行 LED 控制后调用 `/api/hardware/ack`。
6. 硬件上传摄像头图片到 `/api/hardware/image`，前端安防事件应出现识别记录。

## 13. 最小硬件伪代码

```text
loop:
  every 2s:
    POST /api/hardware/status

  every 1s:
    commands = GET /api/hardware/commands?device_id=arduino-uno-01
    for command in commands:
      if command.device == "light":
        control LED according to command.action and command.value
      POST /api/hardware/ack with command_id and status

  when camera captures image:
    POST /api/hardware/image as multipart form
```
"""


USER_MANUAL = """# 智能家居平台用户操作手册

更新日期：2026-07-09

## 1. 启动系统

1. 双击项目根目录 `一键局域网启动.bat`。
2. 等待后端和前端两个窗口启动。
3. 电脑浏览器访问 `http://127.0.0.1:5173`。
4. 手机同 WiFi 访问脚本显示的局域网地址。
5. 手机需要调用摄像头时，安卓手机开启 USB 调试，使用 `http://127.0.0.1:5173`。

## 2. 登录与账号

默认演示账号：

```text
账号: test
密码: 123456
```

登录后：

- 点击头像可查看或编辑个人资料。
- 不同账号的住户、人脸样本、设备、事件和统计数据互相隔离。
- 同一账号下不能重复添加同名住户。

## 3. 首页

首页用于快速查看家庭状态：

- 顶部显示“Hi，安”和头像。
- 主摄像头卡片显示当前房间画面。
- 左侧白色短条代表可拖动切换下层房间卡片。
- 常用设备卡片可进入设备详情。
- 底部导航切换首页、设备、安防、统计。

## 4. 设备页

设备页显示全部设备：

- 客厅灯。
- 风扇。
- 空调。
- 客厅摄像头。
- 入户门。
- 窗户。
- 卧室/厨房扩展设备。

点击设备卡片进入二级界面。开关按钮只改变按钮状态，不应让整张卡片变黑。设备控制会创建后端命令，硬件需要拉取并 ack。

## 5. 灯光控制

客厅灯二级页支持：

- 开灯/关灯。
- 拖拽亮度圆环调整亮度。
- 20%、40%、60%、80%、100% 快捷亮度。
- 定时开关展示。
- 命令状态展示。

如果命令一直没有 ack，前端可显示 pending 或 sent 状态，说明硬件还未确认。

## 6. 安防页

安防页分三块：

1. 摄像头画面和门禁操作：通过、拒绝、询问。
2. 住户管理：添加住户、信息管理。
3. 识别功能：消防栓/灭火器识别、无人机识别。

## 6.1 添加住户

添加住户时填写：

- 姓名。
- 性别。
- 手机号。
- 授权状态。
- 5 张人脸照片。

拍照入口可以逐张追加；相册入口必须一次选择 5 张。照片不足 5 张时不允许提交。

## 6.2 信息管理

信息管理中可以查看当前账号下的住户：

- 姓名。
- 性别。
- 手机号。
- 授权状态。
- 照片/头像。

删除住户后，该账号下的人脸识别不会再将其作为授权人员。

## 6.3 拍照识别

手机摄像头识别流程：

1. 点击“拍照识别”。
2. 浏览器弹出摄像头权限。
3. 对准人脸。
4. 前端连续截帧提交给后端。
5. 同一授权住户连续 8 帧置信度达到 75% 及以上后，判定通过。

如果提示没有检测到清晰人脸，可调整光线、距离和角度。

## 6.4 消防栓/灭火器识别与无人机识别

点击对应按钮后，可选择拍照或上传照片。系统调用 YOLO 模型识别：

- 消防栓/灭火器：用于消防物资巡检演示。
- 无人机：用于安防异常检测演示。

识别结果会写入识别结果表和事件记录。

## 7. 统计页

统计页支持：

- 日视图。
- 周视图。
- 月视图。
- 日期选择。
- 能耗环形图。
- Usage tips。
- Energy consumption 柱状图。

演示账号 `test / 123456` 已有 2026 全年数据。切换日期、周、月应显示不同统计结果。

## 8. 硬件联调观察

前端点击设备控制后，可通过以下接口观察闭环：

- `/api/devices/{device_id}/commands`：前端创建命令。
- `/api/hardware/commands`：硬件拉取命令。
- `/api/hardware/ack`：硬件确认命令。
- `/api/events`：查看事件记录。

## 9. 常见问题

## 9.1 手机不能调用摄像头

原因通常是手机浏览器禁止非 HTTPS 局域网页面调用摄像头。解决方式：

1. 安卓手机开启 USB 调试。
2. 连接电脑。
3. 运行 `一键局域网启动.bat`，脚本会自动执行 ADB reverse。
4. 手机打开 `http://127.0.0.1:5173`。

## 9.2 统计页没有数据

登录 `test / 123456`。如果仍为空，运行：

```text
一键修复test账号统计数据.bat
```

## 9.3 无人机或消防栓识别不准

先确认后端加载的是最新权重：

```http
GET /api/recognition/capabilities
GET /api/yolo/workspace/status
```

如仍不准，需要补充样本并重新训练，详见 `yolo/README.md`。
"""


DEMO_SCRIPT = """# 智能家居平台验收演示脚本

更新日期：2026-07-09

## 1. 演示前准备

- 电脑连接稳定 WiFi。
- 双击 `一键局域网启动.bat`。
- 准备安卓手机并开启 USB 调试，用于摄像头人脸识别。
- 登录演示账号 `test / 123456`。
- 准备消防栓/灭火器图片、无人机图片、住户人脸照片 5 张。
- 如果硬件组设备未就绪，使用本地上传和后端命令接口演示闭环。

## 2. 固定演示路线

1. 打开首页，说明这是移动端 Web App，可局域网访问。
2. 展示首页房间摄像头卡片、温度、门窗、常用设备。
3. 进入设备页，点击客厅灯。
4. 调整灯光开关和亮度，说明后端会生成命令。
5. 打开后端接口文档 `/docs`，展示硬件拉取命令和 ack 接口。
6. 进入安防页，展示摄像头画面区和通过/拒绝/询问三按钮。
7. 添加住户，上传 5 张照片。
8. 点击拍照识别，使用手机摄像头连续识别人脸。
9. 上传消防栓/灭火器图片，展示识别结果和事件记录。
10. 上传无人机图片，展示安防告警事件。
11. 进入统计页，切换日、周、月和不同日期。
12. 展示 `test` 账号下全年统计数据。
13. 总结软硬件接口：状态上报、图片上传、命令拉取、ack 确认。

## 3. 讲解词要点

- 软件组负责平台、数据库、AI、接口和 GUI；硬件组负责传感器和执行器。
- 平台不是静态界面，控制命令会落入数据库。
- 命令状态有 `pending`、`sent`、`acked`、`failed`，可追踪。
- 识别功能同时支持真实模型和演示兜底。
- 手机摄像头调用需要安全上下文，安卓演示使用 ADB reverse。
- 账号已经隔离，不同登录用户拥有独立住户和设备数据。

## 4. 硬件在线演示

如果硬件在线：

1. 硬件调用 `/api/hardware/status`，首页温度/门窗状态更新。
2. 前端点击开灯。
3. 硬件调用 `/api/hardware/commands`，拿到 `device=light action=on`。
4. 硬件点亮 LED。
5. 硬件调用 `/api/hardware/ack`。
6. 前端或数据库显示命令 `acked`。
7. 硬件摄像头调用 `/api/hardware/image` 上传照片。

## 5. 无硬件兜底演示

如果硬件不稳定：

- 用前端设备页创建命令，展示数据库中的命令记录。
- 用 curl 或接口文档模拟硬件拉取命令。
- 用接口文档模拟 ack。
- 用安防页上传图片模拟摄像头画面。
- 用 `test / 123456` 账号展示全年统计数据。

## 6. 演示风险与处理

| 风险 | 处理 |
| --- | --- |
| 手机摄像头打不开 | 使用 USB 调试 + ADB reverse，手机打开 `http://127.0.0.1:5173` |
| 统计页无数据 | 运行 `一键修复test账号统计数据.bat`，登录 `test / 123456` |
| YOLO 识别失败 | 换准备好的样例图，或说明已预留训练流程 |
| 硬件无法联网 | 使用接口文档模拟硬件请求 |
| 命令未 ack | 说明命令状态追踪机制，并用 `/api/hardware/ack` 手动确认 |

## 7. 答辩收束

最后强调：

- 产品流程完整。
- 软硬件接口清晰。
- AI 识别和门禁白名单有数据闭环。
- 有真实统计数据和演示兜底方案。
- 四人分工明确，后续可继续扩展 APK、MQTT、更多传感器和更大数据集训练。
"""


HANDOFF = """# 软件组组内交付清单

更新日期：2026-07-09

## 1. 当前交付状态

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| 前端 Web App | 已完成主流程 | 首页、设备、安防、统计、登录与个人资料 |
| 后端 FastAPI | 已完成主接口 | 前端接口、硬件接口、识别接口、统计接口 |
| SQLite 数据库 | 已完成 | 账号隔离、设备、住户、日志、命令、事件、识别结果 |
| 硬件接口 | 已完成协议 | 状态上报、图片上传、命令拉取、ack |
| 人脸识别 | 可演示/可扩展 | 5 张照片录入、embedding、连续 8 帧 75% 通过 |
| YOLO 识别 | 已接入 | 消防栓/灭火器、无人机、人物、灯泡 |
| 统计数据 | 已补齐 | `test / 123456` 下有 2026 全年 8760 条状态日志 |
| 文档 | 已更新 | README、产品手册、接口协议、用户手册、演示脚本 |

## 2. 建议四人分工

## 成员 A：前端与体验

负责：

- 首页、设备页、安防页、统计页的视觉和交互。
- 移动端适配、底部导航层级、页面滚动遮挡修复。
- 摄像头调用、图片上传、连续识别进度展示。
- 设备卡片和二级控制页维护。

验收前重点检查：

- 手机端页面不被底部导航遮挡。
- 设备开关只改变按钮，不破坏卡片视觉。
- 统计页切换日期确实刷新。

## 成员 B：后端与数据库

负责：

- FastAPI 接口维护。
- SQLite 表结构和账号隔离。
- 设备、住户、命令、事件、统计数据落库。
- `test / 123456` 演示数据维护。

验收前重点检查：

- `/api/health` 正常。
- `/api/stats/summary` 按账号、日期返回不同数据。
- 命令从创建到 ack 状态正确。
- 同一账号不能重复添加同名住户。

## 成员 C：AI 与识别

负责：

- YOLO 权重和数据集维护。
- 消防栓/灭火器、无人机样本补充。
- 人脸样本录入和 embedding 生成。
- 识别接口能力检查。

验收前重点检查：

- `GET /api/recognition/capabilities` 显示权重加载状态。
- 样例消防栓/灭火器和无人机能识别。
- 住户录入必须 5 张照片。
- 人脸识别阈值为 75%，连续 8 帧通过。

## 成员 D：软硬件联调与文档演示

负责：

- 和硬件组冻结接口字段。
- 维护 Word 版接口协议。
- 准备演示脚本、PPT 要点、备用样例图。
- 验收现场按固定路线演示。

验收前重点检查：

- 硬件能访问后端 IP。
- 摄像头图片能 POST 到 `/api/hardware/image`。
- 灯控命令能 GET 到 `/api/hardware/commands`。
- 硬件能 POST `/api/hardware/ack`。

## 3. 必交文件

建议发给组员和验收负责人：

- `README.md`
- `一键局域网启动.bat`
- `一键修复test账号统计数据.bat`
- `frontend/`
- `backend/`
- `docs/`
- `yolo/`
- `scripts/`
- `tests/`
- `项目背景/`

## 4. 不建议打包的文件

- `.venv/`
- `frontend/node_modules/`
- `frontend/dist/`
- `.pytest_cache/`
- `__pycache__/`
- 运行日志和临时截图。

## 5. 验收前检查清单

| 检查项 | 结果 |
| --- | --- |
| 双击 `一键局域网启动.bat` 可启动 | 待现场确认 |
| 电脑可打开 `http://127.0.0.1:5173` | 待现场确认 |
| 后端 `/api/health` 返回 ok | 待现场确认 |
| 登录 `test / 123456` 成功 | 待现场确认 |
| 统计页有日/周/月数据 | 待现场确认 |
| 设备页能创建灯光命令 | 待现场确认 |
| 安防页能添加 5 张照片住户 | 待现场确认 |
| 手机摄像头权限可用 | 待现场确认 |
| 消防栓/灭火器样例可识别 | 待现场确认 |
| 无人机样例可识别 | 待现场确认 |
| 硬件组能拉取命令并 ack | 待联调确认 |

## 6. 沟通规则

- 接口字段变更必须先改 `docs/软硬件接口协议.md`，再通知硬件组。
- 前端新增页面功能时，同步更新 `docs/用户操作手册.md`。
- 模型权重变化时，同步更新 `yolo/README.md`。
- 验收流程变化时，同步更新 `docs/演示脚本.md`。
"""


APP_PACKAGING = """# APP 打包说明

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
"""


YOLO_README = """# 智能家居 YOLO 与人脸识别工作区

更新日期：2026-07-09

本目录保存软件组的识别模型、训练数据和训练脚本。后端会优先加载最新微调模型。

## 1. 当前权重优先级

后端按以下顺序寻找物体识别权重：

```text
yolo/runs/smart-home-objects-v5/weights/best.pt
yolo/runs/smart-home-objects-v4/weights/best.pt
yolo/runs/smart-home-objects-v3/weights/best.pt
yolo/runs/smart-home-objects-v2/weights/best.pt
yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt
```

当前推荐使用：

```text
yolo/runs/smart-home-objects-v5/weights/best.pt
```

## 2. 目录结构

```text
yolo/
  data/smart_home.yaml
  data/dataset_sources.json
  datasets/
    smart-home-objects/images/train
    smart-home-objects/images/val
    smart-home-objects/labels/train
    smart-home-objects/labels/val
    faces/raw
  runs/
    smart-home-objects-v5/
    faces/
  scripts/
    bootstrap_objects_from_uploads.py
    curate_objects_dataset.py
    import_objects.py
    source_audit.py
    train_faces.py
    train_objects.py
    validate_objects.py
```

## 3. 物体识别类别

`data/smart_home.yaml` 使用 4 个训练类别：

| id | label | 中文 |
| --- | --- | --- |
| 0 | `person` | 人物 |
| 1 | `drone` | 无人机 |
| 2 | `fire_extinguisher` | 灭火器/消防器材 |
| 3 | `light_bulb` | 灯泡 |

后端额外使用通用 COCO 模型对 `fire hydrant` 做兜底检测，并映射为：

```text
fire_hydrant
```

## 4. 模型增强记录

旧模型对消防栓和无人机样例识别不稳定，因此进行了数据补充和增强：

- 从历史上传图片中收集候选样本。
- 门口摄像头、人脸照片等无关图片作为背景负样本。
- 对消防栓和无人机样本做翻转、亮度、暗光、灰度、噪声、模糊等增强。
- 将用户提供的消防栓和 3 张无人机图片加入训练集。
- 使用 `smart-home-objects-v5` 作为当前最新模型。

效果摘要：

```text
v5 validation: precision 0.956, recall 0.991, mAP50 0.995, mAP50-95 0.903
manual fire hydrant check: v3 confidence 0.352 -> v4 confidence 0.960
manual drone check: v4 missed 3/3 user drone images -> v5 detects them
hard negative check: door-camera frames false positive reduced to 0
```

## 5. 常用命令

校验数据集：

```powershell
python yolo/scripts/validate_objects.py --dataset-root yolo/datasets/smart-home-objects
```

训练物体识别模型：

```powershell
python yolo/scripts/train_objects.py --data yolo/data/smart_home.yaml --model yolo/runs/smart-home-objects-v4/weights/best.pt --epochs 20 --imgsz 640 --project yolo/runs --name smart-home-objects-v5
```

从上传目录整理样本：

```powershell
python yolo/scripts/curate_objects_dataset.py --source backend/uploads --dataset-root yolo/datasets/smart-home-objects --weights yolo/xiaofangshuanAndMiehuoqi/train-4/weights/best.pt --summary yolo/runs/curate_objects_summary.json
```

导入外部 YOLO 数据集：

```powershell
python yolo/scripts/import_objects.py --source path/to/export-or-export.zip --target yolo/datasets/smart-home-objects
```

## 6. 人脸识别数据

安防页添加住户时，每位住户必须上传 5 张照片。样本保存到：

```text
yolo/datasets/faces/raw/{scoped_face_token}/
```

重新生成 embedding：

```powershell
python yolo/scripts/train_faces.py --raw-dir yolo/datasets/faces/raw --output yolo/runs/faces/face_manifest.json --embeddings-output yolo/runs/faces/embeddings.json
```

后端识别接口：

- `POST /api/recognition/faces/enroll`
- `POST /api/recognition/faces/identify`
- `POST /api/recognition/analyze-image`
- `GET /api/recognition/capabilities`
- `GET /api/yolo/workspace/status`

## 7. 前后端关系

硬件摄像头上传图片：

```http
POST /api/hardware/image
```

前端手动上传或拍照识别：

```http
POST /api/recognition/analyze-image
POST /api/recognition/faces/identify
```

识别结果会进入数据库 `recognition_results`，相关告警或联动进入 `events`。硬件组不需要关心训练细节，只需要按接口上传图片、拉取命令和回传 ack。
"""


MODEL_NOTE = """智能家居消防栓/灭火器与无人机模型效果说明

更新日期：2026-07-09

当前后端优先加载 yolo/runs/smart-home-objects-v5/weights/best.pt。

训练类别：
1. person
2. drone
3. fire_extinguisher
4. light_bulb

消防栓说明：
后端同时使用通用 COCO 模型对 fire hydrant 做兜底映射，返回 label 为 fire_hydrant。用户提供的消防栓样例已加入增强训练和校验流程，实测识别效果明显提升。

无人机说明：
旧模型对用户提供的 3 张无人机图片漏检。已将这些样例及增强样本加入训练集，v5 模型可识别对应图片。

当前验证摘要：
v5 validation: precision 0.956, recall 0.991, mAP50 0.995, mAP50-95 0.903
manual fire hydrant check: v3 confidence 0.352 -> v4 confidence 0.960
manual drone check: v4 missed 3/3 user drone images -> v5 detects them
hard negative check: old model false positive high; v4/v5 on door-camera hard negatives reduced to 0

后续如继续提升精度，建议：
1. 补充更多真实校园/街景消防栓图片。
2. 补充多角度、多背景、多尺寸无人机图片。
3. 标注时保证目标框覆盖完整机身和旋翼。
4. 每次新增数据后运行 validate_objects.py，再训练新版本权重。
"""


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8")


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.size = Pt(9)
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    paragraph.paragraph_format.space_after = Pt(0)


def add_code_paragraph(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(4)
    run = paragraph.add_run(text)
    run.font.name = "Consolas"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)


def maybe_add_table(doc: Document, line: str, lines: list[str], index: int) -> tuple[bool, int]:
    if not (line.startswith("|") and line.endswith("|")):
        return False, index
    rows = [line]
    cursor = index + 1
    while cursor < len(lines) and lines[cursor].startswith("|") and lines[cursor].endswith("|"):
        rows.append(lines[cursor])
        cursor += 1
    if len(rows) < 2 or not re.match(r"^\|\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|$", rows[1]):
        return False, index

    data = []
    for raw in [rows[0], *rows[2:]]:
        cells = [cell.strip().replace("`", "") for cell in raw.strip("|").split("|")]
        data.append(cells)
    table = doc.add_table(rows=len(data), cols=len(data[0]))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.style = "Table Grid"
    for r, row in enumerate(data):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_text(cell, value, bold=(r == 0))
            if r == 0:
                set_cell_shading(cell, "F2F4F7")
    doc.add_paragraph()
    return True, cursor


def configure_doc(doc: Document, title: str) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for style_name, size, color in [
        ("Heading 1", 16, RGBColor(0x2E, 0x74, 0xB5)),
        ("Heading 2", 13, RGBColor(0x2E, 0x74, 0xB5)),
        ("Heading 3", 12, RGBColor(0x1F, 0x4D, 0x78)),
    ]:
        style = styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.color.rgb = color
        style.font.bold = True
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(6)

    header = section.header.paragraphs[0]
    header.text = title
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.runs[0].font.size = Pt(9)
    header.runs[0].font.color.rgb = RGBColor(0x66, 0x72, 0x85)

    footer = section.footer.paragraphs[0]
    footer.text = "Smart Home Control Platform"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.runs[0].font.size = Pt(9)
    footer.runs[0].font.color.rgb = RGBColor(0x66, 0x72, 0x85)


def markdown_to_docx(md_path: Path, docx_path: Path) -> None:
    text = md_path.read_text(encoding="utf-8")
    title = next((line.removeprefix("#").strip() for line in text.splitlines() if line.startswith("# ")), md_path.stem)
    doc = Document()
    configure_doc(doc, title)

    in_code = False
    code_lines: list[str] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if line.startswith("```"):
            if in_code:
                add_code_paragraph(doc, "\n".join(code_lines))
                code_lines = []
                in_code = False
            else:
                in_code = True
            index += 1
            continue
        if in_code:
            code_lines.append(line)
            index += 1
            continue
        if not line.strip():
            index += 1
            continue

        added, new_index = maybe_add_table(doc, line, lines, index)
        if added:
            index = new_index
            continue

        if line.startswith("# "):
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.space_after = Pt(3)
            run = paragraph.add_run(line[2:].strip())
            run.font.name = "Calibri"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            run.font.size = Pt(22)
            run.font.bold = True
            run.font.color.rgb = RGBColor(0x0B, 0x25, 0x45)
        elif line.startswith("## "):
            doc.add_paragraph(line[3:].strip(), style="Heading 1")
        elif line.startswith("### "):
            doc.add_paragraph(line[4:].strip(), style="Heading 2")
        elif line.startswith("- "):
            paragraph = doc.add_paragraph(style="List Bullet")
            paragraph.add_run(line[2:].strip())
        elif re.match(r"^\d+\.\s+", line):
            paragraph = doc.add_paragraph(style="List Number")
            paragraph.add_run(re.sub(r"^\d+\.\s+", "", line).strip())
        else:
            paragraph = doc.add_paragraph()
            # Split inline code only visually by keeping backticks out of final prose.
            paragraph.add_run(line.replace("`", ""))
        index += 1

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(docx_path)


def main() -> None:
    write_text(ROOT / "README.md", README)
    write_text(DOCS / "文档目录.md", DOC_INDEX)
    write_text(DOCS / "项目产品手册.md", PRODUCT_MANUAL)
    write_text(DOCS / "软硬件接口协议.md", INTERFACE_DOC)
    write_text(DOCS / "用户操作手册.md", USER_MANUAL)
    write_text(DOCS / "演示脚本.md", DEMO_SCRIPT)
    write_text(DOCS / "软件组组内交付清单.md", HANDOFF)
    write_text(DOCS / "APP打包说明.md", APP_PACKAGING)
    write_text(YOLO / "README.md", YOLO_README)
    write_text(YOLO / "xiaofangshuanAndMiehuoqi" / "效果说明.txt", MODEL_NOTE)

    markdown_to_docx(DOCS / "项目产品手册.md", DOCS / "项目产品手册.docx")
    markdown_to_docx(DOCS / "软硬件接口协议.md", DOCS / "智能家居平台软硬件接口协议.docx")


if __name__ == "__main__":
    main()
