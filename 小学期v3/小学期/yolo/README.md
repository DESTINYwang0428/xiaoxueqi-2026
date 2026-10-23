# 智能家居 YOLO 与人脸识别工作区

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
