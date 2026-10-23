from ultralytics import YOLO
import cv2

# 自动下载轻量化预训练模型yolov8n.pt
model = YOLO("yolov8n.pt")

# 打开电脑摄像头
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

print("摄像头启动，按键盘 q 关闭窗口")
while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        print("读取摄像头画面失败")
        break

    # 推理识别，置信度0.5以下不显示
    results = model(frame, conf=0.5)
    draw_frame = results[0].plot()

    # 弹出识别画面窗口
    cv2.imshow("YOLO实时检测", draw_frame)

    # 模拟智能家居逻辑：识别灯泡打印开灯指令
    class_names = results[0].names
    for cls_id in results[0].boxes.cls:
        cls_name = class_names[int(cls_id)]
        if cls_name == "light":
            print("【告警】检测到灯泡，下发开灯控制指令")

    # 按q退出
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()