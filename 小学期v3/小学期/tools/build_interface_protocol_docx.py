from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "智能家居平台软硬件接口协议.docx"


BLUE = RGBColor(46, 116, 181)
DARK = RGBColor(31, 77, 120)
GRAY = RGBColor(85, 85, 85)
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F2F4F7"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "DADCE0")


def set_run_font(run, size: int | None = None, bold: bool | None = None, color: RGBColor | None = None) -> None:
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def style_doc(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(0.82)
    section.bottom_margin = Inches(0.82)
    section.left_margin = Inches(0.86)
    section.right_margin = Inches(0.86)
    section.header_distance = Inches(0.45)
    section.footer_distance = Inches(0.45)

    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.18

    for name, size, color, before, after in [
        ("Heading 1", 16, BLUE, 14, 7),
        ("Heading 2", 13, BLUE, 10, 5),
        ("Heading 3", 11, DARK, 8, 4),
    ]:
        style = doc.styles[name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.color.rgb = color
        style.font.bold = True
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)


def add_title(doc: Document) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("智能家居平台软硬件接口协议")
    set_run_font(run, 22, True, RGBColor(0, 0, 0))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(14)
    run = p.add_run("硬件组联调版 v2.0 | 更新日期：2026-07-08")
    set_run_font(run, 10, False, GRAY)

    meta = doc.add_table(rows=3, cols=2)
    meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta.autofit = False
    widths = [Cm(3.2), Cm(12.8)]
    rows = [
        ("适用对象", "软件组、硬件组、联调验收人员"),
        ("核心目标", "摄像头画面传输；GUI 控制灯开关；命令状态可追踪"),
        ("服务地址", "本机：http://127.0.0.1:8000；局域网：http://电脑局域网IP:8000"),
    ]
    fill_table(meta, rows, widths, header=False)


def add_para(doc: Document, text: str, style: str | None = None) -> None:
    p = doc.add_paragraph(style=style)
    run = p.add_run(text)
    set_run_font(run)


def add_bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        run = p.add_run(item)
        set_run_font(run)
        p.paragraph_format.space_after = Pt(3)


def add_numbers(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Number")
        run = p.add_run(item)
        set_run_font(run)
        p.paragraph_format.space_after = Pt(3)


def add_code(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.35)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(text)
    run.font.name = "Consolas"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(9)


def fill_table(table, rows: list[tuple[str, ...]], widths, header: bool = True) -> None:
    set_table_borders(table)
    if len(table.rows) < len(rows):
        for _ in range(len(rows) - len(table.rows)):
            table.add_row()
    for row_idx, row_data in enumerate(rows):
        for col_idx, value in enumerate(row_data):
            cell = table.cell(row_idx, col_idx)
            cell.width = widths[col_idx]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            if row_idx == 0 and header:
                set_cell_shading(cell, LIGHT_BLUE)
            elif not header and col_idx == 0:
                set_cell_shading(cell, LIGHT_GRAY)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(value)
            set_run_font(run, 9, row_idx == 0 and header)


def add_table(doc: Document, rows: list[tuple[str, ...]], widths_cm: list[float], header: bool = True) -> None:
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = [Cm(value) for value in widths_cm]
    fill_table(table, rows, widths, header=header)


def build() -> None:
    doc = Document()
    style_doc(doc)
    add_title(doc)

    doc.add_heading("1. 硬件范围与型号", level=1)
    add_para(doc, "根据项目背景中的《智能家居系统任务要求》PPT，本系统硬件侧以 Arduino Uno R3 开发板为核心，通过 USB 与电脑连接，并由软件平台通过 HTTP 接口完成状态接收、图片接收、命令下发和执行确认。")
    add_table(
        doc,
        [
            ("硬件/模块", "PPT 中的型号或名称", "软件平台对接方式"),
            ("主控开发板", "Arduino Uno R3", "默认硬件 ID：arduino-uno-01；通过 HTTP 桥接脚本或联网模块访问后端"),
            ("监控摄像头模块", "摄像头", "拍照后调用 POST /api/hardware/image 上传图片"),
            ("照明模块", "LED 灯", "硬件拉取 light/on 或 light/off 命令后控制 LED；value 表示亮度 0-100"),
            ("风扇/电动控制模块", "风扇、电动控制模块", "预留 fan/on、fan/off 命令"),
            ("环境传感器", "温湿度传感器、烟雾传感器", "通过 POST /api/hardware/status 上报状态"),
            ("门禁/身份模块", "RFID 射频模块、语音模块", "预留门禁事件与语音交互扩展接口"),
        ],
        [3.2, 4.1, 8.4],
    )
    add_para(doc, "Arduino Uno R3 具备 14 个数字输入/输出引脚，其中 3、5、6、9、10、11 可作为 PWM 输出；因此 LED 亮度控制建议接到 PWM 引脚。PPT 还提到 6 个模拟输入，可用于读取传感器电压。")

    doc.add_heading("2. 当前软件完成情况", level=1)
    add_bullets(doc, [
        "前端：已完成移动端 Web App，包含主页、设备、安防、统计页面；支持灯开关、亮度控制、摄像头上传入口和设备二级页。",
        "后端：已完成 FastAPI 服务，包含硬件状态上报、摄像头图片上传、GUI 命令创建、硬件命令拉取、ack 确认、历史查询和统计接口。",
        "数据库：SQLite 数据库已包含 devices、status_logs、commands、events、recognition_results、members、users、automation_rules 等表；App 账号侧数据已按 user_id 隔离。",
        "联调重点：第一阶段硬件组只需要完成摄像头图片上传和灯的开关控制。"
    ])

    doc.add_heading("3. 基本约定", level=1)
    add_table(
        doc,
        [
            ("项目", "约定"),
            ("后端本机地址", "http://127.0.0.1:8000"),
            ("后端局域网地址", "http://电脑局域网IP:8000，运行一键局域网启动.bat 后窗口会显示"),
            ("默认硬件 ID", "arduino-uno-01"),
            ("数据格式", "普通接口使用 JSON；图片上传使用 multipart/form-data"),
            ("时间格式", "YYYY-MM-DD HH:mm:ss；硬件不传 timestamp 时后端使用服务器当前时间"),
            ("命令状态", "pending -> sent -> acked 或 failed"),
        ],
        [3.4, 12.3],
    )

    doc.add_heading("3.1 App 账号隔离请求头", level=2)
    add_para(doc, "移动端 App 登录后，前端会在账号相关接口中自动携带 X-User-Id 请求头。后端用该请求头隔离住户白名单、设备列表、控制命令、事件记录和识别结果。")
    add_code(doc, "X-User-Id: user-xxxx")
    add_bullets(doc, [
        "同一账号下不允许重复添加同名住户，也不允许重复使用同一个 face_token。",
        "不同账号之间的住户、人脸识别数据和设备列表互不影响。",
        "硬件组第一版可以不传 X-User-Id，后端会使用默认账号数据，原有硬件接口字段不变。",
    ])

    doc.add_heading("4. 联调核心流程", level=1)
    doc.add_heading("4.1 摄像头画面传输", level=2)
    add_numbers(doc, [
        "摄像头拍照或采集一帧图片。",
        "硬件端以 multipart/form-data 调用 POST /api/hardware/image。",
        "后端保存图片到 backend/uploads/。",
        "后端调用识别模块，并将结果写入 recognition_results 表。",
        "如果识别到无人机、消防目标或灯泡，后端写入事件；识别到灯泡且规则开启时生成 light/on 命令。",
    ])
    doc.add_heading("4.2 GUI 控制灯开关", level=2)
    add_numbers(doc, [
        "用户在前端点击客厅灯开关。",
        "前端调用 POST /api/devices/light/commands 创建命令。",
        "后端将命令写入 commands 表，初始状态为 pending。",
        "硬件每 1 秒调用 GET /api/hardware/commands 拉取命令。",
        "后端将 pending 命令标记为 sent 并返回给硬件。",
        "硬件执行 LED 开关或 PWM 亮度控制。",
        "硬件调用 POST /api/hardware/ack 确认执行成功或失败。",
    ])

    doc.add_heading("5. 接口一：硬件上传状态", level=1)
    add_para(doc, "用于硬件主动上报传感器和执行器状态。建议每 2-5 秒上传一次。")
    add_code(doc, "POST /api/hardware/status\nContent-Type: application/json")
    add_code(doc, '{\n  "device_id": "arduino-uno-01",\n  "temperature": 28.5,\n  "light": "off",\n  "light_brightness": 65,\n  "door": "closed",\n  "window": "open",\n  "fan": "off",\n  "timestamp": "2026-07-08 09:30:00"\n}')
    add_table(
        doc,
        [
            ("字段", "类型", "必填", "说明"),
            ("device_id", "string", "是", "硬件主控 ID，默认 arduino-uno-01"),
            ("temperature", "number", "是", "温度，单位摄氏度"),
            ("light", "string", "是", "灯状态：on 或 off"),
            ("light_brightness", "number", "是", "亮度：0-100"),
            ("door", "string", "是", "门状态：open 或 closed"),
            ("window", "string", "是", "窗状态：open 或 closed"),
            ("fan", "string", "是", "风扇状态：on 或 off"),
            ("timestamp", "string/null", "否", "不传则后端使用当前时间"),
        ],
        [3.0, 2.6, 1.7, 8.3],
    )

    doc.add_heading("6. 接口二：硬件上传摄像头图片", level=1)
    add_para(doc, "这是硬件组实现摄像头画面传输的核心接口。")
    add_code(doc, "POST /api/hardware/image\nContent-Type: multipart/form-data")
    add_table(
        doc,
        [
            ("字段", "类型", "必填", "说明"),
            ("device_id", "string", "是", "硬件主控 ID，例如 arduino-uno-01"),
            ("camera_id", "string", "是", "摄像头 ID，例如 living-room-camera"),
            ("image", "file", "是", "jpg、png 或 webp 图片文件"),
        ],
        [3.0, 2.6, 1.7, 8.3],
    )
    add_code(doc, 'curl.exe -X POST "http://127.0.0.1:8000/api/hardware/image" ^\n  -F "device_id=arduino-uno-01" ^\n  -F "camera_id=living-room-camera" ^\n  -F "image=@C:\\Users\\MSN\\Desktop\\test.jpg"')
    add_para(doc, "返回内容包含 ok、recognition_mode、image_path、recognitions 和 automation_triggered。recognitions 中的 label 可能为 person、drone、fire_extinguisher、fire_hydrant 或 light_bulb。")
    add_table(
        doc,
        [
            ("识别 label", "中文说明", "后端处理"),
            ("person", "人物", "写入识别结果，可用于后续安防扩展"),
            ("drone", "无人机", "写入识别结果和安防事件"),
            ("fire_extinguisher", "灭火器", "写入消防巡检事件"),
            ("fire_hydrant", "消防栓", "写入消防巡检事件"),
            ("light_bulb", "灯泡", "规则开启时生成 light/on 命令"),
        ],
        [3.4, 3.0, 9.3],
    )

    doc.add_heading("7. 接口三：GUI 创建灯控命令", level=1)
    add_para(doc, "该接口主要由前端调用；硬件组联调时也可以手动调用它来制造一条灯控命令。")
    add_code(doc, "POST /api/devices/light/commands\nContent-Type: application/json")
    add_code(doc, '{\n  "device": "light",\n  "action": "on",\n  "value": 80,\n  "reason": "remote_control"\n}')
    add_table(
        doc,
        [
            ("字段", "类型", "说明"),
            ("device", "string", "控制对象，客厅灯固定为 light"),
            ("action", "string", "on 或 off"),
            ("value", "number/null", "亮度 0-100；关灯可传 0"),
            ("reason", "string", "命令来源，GUI 远程控制为 remote_control"),
        ],
        [3.2, 3.0, 9.5],
    )

    doc.add_heading("8. 接口四：硬件拉取控制命令", level=1)
    add_para(doc, "硬件端建议每 1 秒轮询一次。没有命令时返回空数组。")
    add_code(doc, "GET /api/hardware/commands?device_id=arduino-uno-01")
    add_code(doc, '[\n  {\n    "command_id": "6d3b6c91-4e4e-4b8b-a69a-0e6e2c4d6f2d",\n    "hardware_id": "arduino-uno-01",\n    "device": "light",\n    "action": "on",\n    "value": 80,\n    "reason": "remote_control",\n    "status": "sent"\n  }\n]')
    add_table(
        doc,
        [
            ("device", "action", "value", "硬件动作"),
            ("light", "on", "1-100", "打开 LED，并按 value 设置 PWM 亮度"),
            ("light", "off", "0/null", "关闭 LED"),
            ("fan", "on/off", "null", "预留风扇控制"),
            ("door", "open/close", "null", "预留门禁控制"),
        ],
        [2.7, 2.8, 2.4, 7.8],
    )
    add_para(doc, "第一阶段硬件组只需要实现 light/on 和 light/off。")

    doc.add_heading("9. 接口五：硬件确认命令", level=1)
    add_para(doc, "硬件执行完命令后必须回调确认，否则 GUI 无法知道命令是否真正完成。")
    add_code(doc, "POST /api/hardware/ack\nContent-Type: application/json")
    add_code(doc, '{\n  "command_id": "6d3b6c91-4e4e-4b8b-a69a-0e6e2c4d6f2d",\n  "status": "acked",\n  "message": "light turned on"\n}')
    add_bullets(doc, [
        "status=acked：后端同步更新 devices 表中的设备状态。",
        "status=failed：后端保存失败原因，GUI 可显示故障。",
        "command_id 必须使用拉取命令时返回的原始值。",
    ])

    doc.add_heading("10. 推荐硬件端主循环", level=1)
    add_code(doc, "启动硬件\n  |-- 每 2-5 秒 POST /api/hardware/status 上报状态\n  |-- 摄像头拍到图片时 POST /api/hardware/image 上传图片\n  |-- 每 1 秒 GET /api/hardware/commands 拉取命令\n          |-- 收到 light/on：打开 LED 并设置亮度\n          |-- 收到 light/off：关闭 LED\n          |-- 执行后 POST /api/hardware/ack")

    doc.add_heading("11. Python 硬件桥接示例", level=1)
    add_para(doc, "如果 Arduino Uno R3 本身不能直接联网，可以采用 Arduino Uno -> USB 串口 -> 电脑 Python 脚本 -> HTTP 后端 的桥接方案。")
    add_code(doc, 'import time\nimport requests\n\nBASE_URL = "http://127.0.0.1:8000"\nDEVICE_ID = "arduino-uno-01"\n\ndef poll_commands():\n    commands = requests.get(\n        f"{BASE_URL}/api/hardware/commands",\n        params={"device_id": DEVICE_ID},\n        timeout=5,\n    ).json()\n    for command in commands:\n        ok = True\n        if command["device"] == "light" and command["action"] == "on":\n            brightness = command.get("value") or 100\n            # TODO: 通过串口发送 LED_ON 和 PWM 亮度\n        elif command["device"] == "light" and command["action"] == "off":\n            # TODO: 通过串口发送 LED_OFF\n            pass\n        else:\n            ok = False\n        requests.post(\n            f"{BASE_URL}/api/hardware/ack",\n            json={\n                "command_id": command["command_id"],\n                "status": "acked" if ok else "failed",\n                "message": "ok" if ok else "unsupported command",\n            },\n            timeout=5,\n        )\n\nwhile True:\n    poll_commands()\n    time.sleep(1)')

    doc.add_heading("12. 联调验收清单", level=1)
    add_table(
        doc,
        [
            ("序号", "验收项", "预期结果"),
            ("1", "GET /api/health", "返回 status=ok"),
            ("2", "POST /api/hardware/status", "前端首页状态同步变化，status_logs 增加记录"),
            ("3", "前端点击客厅灯开关", "commands 表新增 pending 命令"),
            ("4", "GET /api/hardware/commands", "硬件拉到 light/on 或 light/off，状态变为 sent"),
            ("5", "POST /api/hardware/ack", "命令变为 acked，devices 表同步灯状态"),
            ("6", "POST /api/hardware/image", "图片保存，recognition_results 增加识别记录"),
            ("7", "上传灯泡图片", "规则开启时生成 light/on 命令"),
        ],
        [1.4, 5.2, 9.1],
    )

    doc.add_heading("13. 常见问题", level=1)
    add_table(
        doc,
        [
            ("问题", "排查方法"),
            ("手机或硬件访问不到后端", "确认电脑和硬件在同一 WiFi；使用局域网 IP；Windows 防火墙允许 Python/Node.js 访问网络。"),
            ("拉取不到命令", "确认前端已点击灯控；device_id 为 arduino-uno-01；命令没有提前 ack。"),
            ("图片上传失败", "请求必须是 multipart/form-data，字段名必须是 device_id、camera_id、image。"),
            ("GUI 点灯但硬件没反应", "依次检查命令创建、命令拉取、硬件执行、ack 回传四个环节。"),
        ],
        [4.4, 11.3],
    )

    for section in doc.sections:
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("智能家居平台软硬件接口协议 | 软件组 / 硬件组联调")
        set_run_font(run, 8, False, GRAY)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
