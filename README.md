# 小学期 2026 · 代码归档

2026 国际学院小学期（DnB26）课程项目代码归档。

> 部分内容已在另一个私有仓库 [`SmartHome-System`](https://github.com/DESTINYwang0428/SmartHome-System) 中，本仓库为**完整快照**用途。

---

## 目录

| 目录 | 内容 |
|---|---|
| `SmartHome/` | 智能家居视觉系统：YOLO 目标检测 + 后端服务 + 前端界面 |
| `小学期v3/小学期/` | 同一项目的后续版本（内容更全） |
| `MinicondaFaceTest/` | 人脸检测实验 |
| `Miniconda_Test/` | UAV 火焰检测实验（YOLOv8） |

## 未纳入仓库的内容

以下内容体积大或可再生成，**没有**放进 git：

| 类型 | 说明 |
|---|---|
| `.venv/`、`site-packages/` | Python 依赖，用 `pip install -r requirements.txt` 重建 |
| `node_modules/` | 前端依赖，用 `npm install` 重建 |
| `__pycache__/`、`*.pyc` | Python 字节码缓存 |
| `yolo/datasets/`、`raw/` | 训练/测试图片数据集 |
| `backend/uploads/` | 运行时用户上传的图片 |
| `*.pt`、`*.onnx`、`*.pth` | 模型权重（`.pt` 可从 `yolo/pretrained/` 或训练脚本重建） |
| `*.zip`、`*.rar` | 打包文件 |
| `*.pptx`、`*.docx`、`*.xlsx` | 课程材料与文档 |
| `.android-maven-cache/` | 前端构建缓存 |

## 环境重建

```bash
# 后端
cd SmartHome/backend
pip install -r requirements.txt

# 前端
cd SmartHome/frontend
npm install
npm run dev
```

## 备注

- 数据集（约 233 MB）未入 git；如需留存，建议作为 GitHub Release 附件上传。
- 仓库含课程期间的测试用图片，**请保持 private**。
