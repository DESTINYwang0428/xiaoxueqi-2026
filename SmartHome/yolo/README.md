# 智能家居 YOLO 与人脸识别工作区

工作目录：`C:\Users\MSN\Desktop\小学期\yolo`

这里放软件组的识别模型训练材料，不把大数据集直接提交进项目。当前后端会优先尝试加载训练好的 YOLO 物体检测权重和人脸 embedding 模型；模型未训练好或运行环境未安装依赖时使用 demo fallback，接口路径不变。

## 1. 目录结构

```text
yolo/
  data/smart_home.yaml
  data/dataset_sources.json
  datasets/
    smart-home-objects/
      images/train
      images/val
      labels/train
      labels/val
    faces/
      raw
      processed
  runs/
  scripts/import_objects.py
  scripts/source_audit.py
  scripts/train_objects.py
  scripts/train_faces.py
  scripts/validate_objects.py
```

## 2. 物体识别类别

`data/smart_home.yaml` 当前类别：

- `person`：人物
- `drone`：无人机
- `fire_extinguisher`：灭火器
- `light_bulb`：灯泡，保留课程附加功能“识别灯泡后开灯”

无人机和灭火器需要我们自己整理数据集训练。可选公开来源：

- Drone：Hugging Face Seraphim Drone Detection Dataset。
- Drone：Roboflow Universe 的 drone detection 数据集/模型搜索页。
- Drone：iMAPLE Long-Range Drone Detection Dataset。
- Fire extinguisher：Roboflow Universe FireExtinguisher 数据集。
- Fire extinguisher：Roboflow Universe / Projet 3A Fire extinguisher detection。
- Fire safety equipment：Zenodo FireSafetyNet，可作为消防器材补充数据。

候选来源已经整理到：

```text
yolo/data/dataset_sources.json
```

后端也提供 `GET /api/yolo/dataset-sources`，前端或手册可以直接读取这份清单。每个来源都需要先检查授权/许可证，再下载或导出到 YOLO 格式。

下载前先跑来源审计：

```powershell
python yolo/scripts/source_audit.py --manifest yolo/data/dataset_sources.json --check-network --output yolo/runs/dataset_source_audit.json
```

当前审计结论：

- Hugging Face Seraphim drone 页面可达，需要安装 `huggingface_hub`，确认授权后可用 `huggingface-cli download`。
- Roboflow Universe 页面直连会被 403 拦截，实际做法是登录/使用 `ROBOFLOW_API_KEY` 导出 YOLOv8 ZIP，再用 `import_objects.py` 导入。
- Zenodo FireSafetyNet 可通过 API 列出文件；其中 `1_FSE Detection.zip` 约 379MB，是灭火器检测最优先候选，但下载前仍需检查授权条款。

下载后统一转换为 YOLO txt 标注格式，放入：

```text
yolo/datasets/smart-home-objects/images/train
yolo/datasets/smart-home-objects/images/val
yolo/datasets/smart-home-objects/labels/train
yolo/datasets/smart-home-objects/labels/val
```

也可以通过接口写入样本：

```http
POST /api/yolo/datasets/object-samples
Content-Type: multipart/form-data
fields: label, split, yolo_label, bbox, image
```

- `label`：`person`、`drone`、`fire_extinguisher`、`light_bulb` 之一。
- `split`：`train` 或 `val`。
- `yolo_label`：可选，YOLO txt 标注行，例如 `1 0.5 0.5 0.2 0.2`。不传时图片会进入数据集，但仍需要后续标注。
- `bbox`：可选，归一化矩形框，例如 `0.25,0.25,0.5,0.5` 或 `{"x":0.25,"y":0.25,"width":0.5,"height":0.5}`。传 `bbox` 时后端会自动转换为 YOLO 标注行。
- `image`：样本图片。

GUI 摄像头弹窗已经接入这个接口：本机摄像头截帧后，可选择类别和训练集/验证集并保存样本。当前 GUI 默认保存画面中心 50% 区域 bbox，正式训练前建议用标注工具复核。

查看当前训练准备状态：

```http
GET /api/yolo/workspace/status
```

如果从 Roboflow、Hugging Face 或 LabelImg 导出了 YOLO 文件夹/ZIP，优先用导入脚本：

```powershell
python yolo/scripts/import_objects.py --source path/to/export-or-export.zip --target yolo/datasets/smart-home-objects
```

脚本会把常见类别名映射到本项目固定类别：

- `drone`、`UAV`、`unmanned_aerial_vehicle` -> `drone`，类别编号 `1`
- `fire-extinguisher`、`fire extinguisher`、`extinguisher` -> `fire_extinguisher`，类别编号 `2`
- `bulb`、`light-bulb`、`lamp` -> `light_bulb`，类别编号 `3`

导入完成后立即运行 `validate_objects.py`，确认 `train/val` 中无人机和灭火器都有覆盖。

训练命令：

```powershell
pip install -r yolo/requirements.txt
python yolo/scripts/validate_objects.py --dataset-root yolo/datasets/smart-home-objects
python yolo/scripts/train_objects.py --data yolo/data/smart_home.yaml --model yolov8n.pt --epochs 80
```

`validate_objects.py` 会检查：

- `train` 和 `val` 是否都有图片和 YOLO txt 标注。
- 无人机 `drone` 是否在 `train`、`val` 中都有标注。
- 灭火器 `fire_extinguisher` 是否在 `train`、`val` 中都有标注。
- 每个图片是否有同名 `.txt` 标注。
- YOLO 标注类别、坐标是否有效。

如果缺少 `train:drone`、`train:fire_extinguisher`、`val:drone` 或 `val:fire_extinguisher` 任意一项，`train_objects.py` 会在调用 Ultralytics 前直接停止，避免用不完整数据训练出不可用模型。

训练完成后，把权重保留在：

```text
yolo/runs/smart-home-objects/weights/best.pt
```

后端能力接口已经声明这个路径：`GET /api/recognition/capabilities`。

只要该文件存在且后端环境能导入 `ultralytics`，后端启动时会自动从 demo fallback 切换到 `yolo_with_demo_face_fallback`，物体识别走真实 YOLO 推理。

## 3. 人脸录入与识别

课程要求至少实现 2 个授权人员通过、1 个未授权人员拒绝。软件接口分两层：

- 人脸录入：`POST /api/recognition/faces/enroll`
- 图片识别：`POST /api/recognition/faces/identify`

前端“安防”页已经接入这两个接口：选择本地人脸照片后，可以录入成员样本，也可以直接调用图片识别验证是否授权。

`POST /api/recognition/faces/enroll` 上传的人脸图片会同时保存到：

```text
yolo/datasets/faces/raw/{face_token}/
```

这样后续执行 `train_faces.py` 时可以直接生成样本清单。

接口允许传 `face_token` 做硬件联调；不传 `face_token` 时，后端会优先加载 `yolo/runs/faces/embeddings.json`，按上传图片和录入样本做最近邻匹配。当前轻量实现会优先尝试 OpenCV 人脸裁剪，读不到有效图片时退回确定性图像 embedding，后续可把裁剪器替换为 YOLO face 模型。

完整链路是：

1. 人脸检测/裁剪模型裁剪人脸区域。
2. `train_faces.py` 为录入样本生成 embedding 均值。
3. `/api/recognition/faces/identify` 为摄像头图片生成 embedding。
4. 与录入白名单向量比对。
4. 授权成功后下发开门命令。

人脸样本建议按人员 token 分文件夹：

```text
yolo/datasets/faces/raw/zhang/*.jpg
yolo/datasets/faces/raw/li/*.jpg
yolo/datasets/faces/raw/stranger/*.jpg
```

生成样本清单：

```powershell
python yolo/scripts/train_faces.py --raw-dir yolo/datasets/faces/raw
```

脚本会同时写入：

```text
yolo/runs/faces/face_manifest.json
yolo/runs/faces/embeddings.json
```

后端启动时如果发现 `embeddings.json`，图片人脸识别会优先走 embedding 匹配；没有该文件时继续保留 `face_token` 联调和 demo fallback。

## 4. 和后端 API 的关系

- 摄像头图片来自硬件：`POST /api/hardware/image`
- 手动上传图片识别：`POST /api/recognition/analyze-image`
- GUI 本机摄像头拍照识别：前端弹窗截帧后调用 `POST /api/recognition/analyze-image`
- GUI 本机摄像头保存 YOLO 样本：前端弹窗截帧后调用 `POST /api/yolo/datasets/object-samples`
- GUI 安防页人脸录入：选择照片后调用 `POST /api/recognition/faces/enroll`
- GUI 安防页人脸图片识别：选择照片后调用 `POST /api/recognition/faces/identify`
- 模型能力：`GET /api/recognition/capabilities`
- 摄像头源：`GET /api/cameras/sources`
- YOLO 工作区状态：`GET /api/yolo/workspace/status`
- 候选数据源：`GET /api/yolo/dataset-sources`
- 物体样本入库：`POST /api/yolo/datasets/object-samples`

这意味着 GUI 不是只改前端颜色：识别结果会写入数据库事件，授权人脸会生成开门命令，灯泡识别会生成开灯命令。
