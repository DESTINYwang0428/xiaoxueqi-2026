import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

import App from "./App";
import { setApiUserId } from "./api";
import type { DashboardSummary, StatsSummary } from "./types";

const dashboard: DashboardSummary = {
  recognition_mode: "demo",
  home_status: {
    temperature: 26.5,
    light: "on",
    light_brightness: 66,
    door: "closed",
    window: "open",
    fan: "off",
    air_quality: "良好",
    offline: false
  },
  devices: {
    light: {
      id: "light",
      name: "客厅灯",
      type: "light",
      room: "客厅",
      status: "on",
      brightness: 66,
      power_watts: 45
    },
    fan: {
      id: "fan",
      name: "风扇",
      type: "fan",
      room: "客厅",
      status: "off",
      brightness: null,
      power_watts: 30
    },
    ac: {
      id: "ac",
      name: "空调",
      type: "ac",
      room: "客厅",
      status: "on",
      brightness: null,
      power_watts: 900
    },
    door: {
      id: "door",
      name: "入户门",
      type: "door",
      room: "门口",
      status: "closed",
      brightness: null,
      power_watts: 8
    },
    window: {
      id: "window",
      name: "窗户",
      type: "window",
      room: "客厅",
      status: "open",
      brightness: null,
      power_watts: 0
    },
    camera: {
      id: "camera",
      name: "客厅摄像头",
      type: "camera",
      room: "客厅",
      status: "online",
      brightness: null,
      power_watts: 5
    }
  },
  members: [
    { id: "member-zhang", name: "张同学", role: "组员", authorized: true, avatar: "张", color: "#7c4dff" },
    { id: "member-li", name: "李同学", role: "组员", authorized: true, avatar: "李", color: "#ff7a59" }
  ],
  events: [
    {
      id: "event-1",
      type: "access",
      title: "人脸识别成功",
      detail: "张同学认证通过",
      severity: "success",
      timestamp: "2026-07-06 09:21:35"
    }
  ],
  automation_rules: []
};

const dayStats: StatsSummary = {
  range: "day",
  energy_today_kwh: 12.8,
  energy_points: [
    { label: "00", value: 0.8 },
    { label: "04", value: 1.7 },
    { label: "08", value: 1.2 }
  ],
  temperature_points: [
    { timestamp: "00:00", value: 23 },
    { timestamp: "06:00", value: 25 },
    { timestamp: "12:00", value: 26.5 }
  ],
  usage: [{ name: "客厅灯", hours: 5.2, color: "#7c4dff" }]
};

const weekStats: StatsSummary = {
  ...dayStats,
  range: "week",
  energy_today_kwh: 36.4,
  energy_points: [
    { label: "一", value: 4.8 },
    { label: "二", value: 5.4 },
    { label: "三", value: 6.2 }
  ],
  usage: [{ name: "空调", hours: 18.6, color: "#5e7cff" }]
};

const monthStats: StatsSummary = {
  ...dayStats,
  range: "month",
  energy_today_kwh: 54.6,
  energy_points: [
    { label: "1周", value: 10.8 },
    { label: "2周", value: 12.4 },
    { label: "3周", value: 14.6 },
    { label: "4周", value: 16.8 }
  ],
  usage: [{ name: "空调", hours: 46.2, color: "#5e7cff" }]
};

describe("Smart home mobile app", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    setApiUserId("");
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: undefined
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/api/dashboard/summary")) {
          return jsonResponse(dashboard);
        }
        if (url.includes("/api/stats/summary?range=week&date=2026-W28")) {
          return jsonResponse(weekStats);
        }
        if (url.includes("/api/stats/summary?range=month&date=2026-07")) {
          return jsonResponse(monthStats);
        }
        if (url.includes("/api/stats/summary")) {
          return jsonResponse(dayStats);
        }
        if (url.includes("/api/auth/login")) {
          return jsonResponse({ user: { id: "user-an", username: "an", display_name: "安", phone: "13800138000", avatar_url: "" } });
        }
        if (url.includes("/api/auth/register")) {
          return jsonResponse({ user: { id: "user-new", username: "new-user", display_name: "新用户", phone: "13900000000", avatar_url: "" } });
        }
        if (url.includes("/api/profile")) {
          return jsonResponse({ user: { id: "user-an", username: "an", display_name: "安同学", phone: "13900000001", avatar_url: "/uploads/avatar.jpg" } });
        }
        if (url.includes("/api/devices/")) {
          return jsonResponse({ command_id: "cmd-1", status: "pending" });
        }
        if (url.includes("/api/members")) {
          return jsonResponse({
            members: [
              {
                id: "member-wang",
                name: "王同学",
                role: "成员",
                gender: "女",
                phone: "13800138000",
                authorized: true,
                face_token: "wang-profile",
                avatar: "王",
                color: "#7c4dff",
                photo_path: "backend/uploads/wang-profile.jpg",
                photo_url: "/uploads/wang-profile.jpg"
              }
            ]
          });
        }
        if (url.includes("/api/recognition/analyze-image")) {
          const body = init?.body as FormData | undefined;
          const target = body?.get("target");
          if (target === "drone") {
            return jsonResponse({
              ok: true,
              recognition_mode: "yolo_with_demo_face_fallback",
              recognitions: [{ label: "drone", confidence: 0.92 }]
            });
          }
          if (target === "fire_hydrant") {
            return jsonResponse({
              ok: true,
              recognition_mode: "yolo_with_demo_face_fallback",
              recognitions: [{ label: "fire_hydrant", confidence: 0.93 }]
            });
          }
          return jsonResponse({
            ok: true,
            recognition_mode: "demo_with_yolo_ready_interfaces",
            recognitions: [
              { label: "person", confidence: 0.88 },
              { label: "fire_extinguisher", confidence: 0.91 }
            ]
          });
        }
        if (url.includes("/api/yolo/datasets/object-samples")) {
          return jsonResponse({
            ok: true,
            label: "fire_extinguisher",
            split: "val",
            image_path: "yolo/datasets/smart-home-objects/images/val/frame.jpg",
            label_path: "yolo/datasets/smart-home-objects/labels/val/frame.txt"
          });
        }
        if (url.includes("/api/recognition/faces/enroll")) {
          return jsonResponse({
            ok: true,
            member: {
              name: "王同学",
              gender: "女",
              phone: "13800138000",
              authorized: true,
              photo_url: "/uploads/wang-profile.jpg"
            },
            training_sample_path: "yolo/datasets/faces/raw/wang/wang-face.jpg",
            next_step: "train_or_refresh_face_embeddings"
          });
        }
        if (url.includes("/api/recognition/faces/identify")) {
          return jsonResponse({
            ok: true,
            authorized: true,
            member: { name: "王同学" },
            match: { face_token: "wang", confidence: 0.75 },
            recognition_mode: "demo_with_yolo_ready_interfaces"
          });
        }
        if (url.includes("/api/recognition/face")) {
          const body = JSON.parse(String(init?.body ?? "{}"));
          const isLi = body.face_token === "li";
          const isStranger = body.face_token === "stranger";
          return jsonResponse(
            isStranger
              ? { authorized: false, member: null, recognition_mode: "demo" }
              : { authorized: true, member: { name: isLi ? "李同学" : "张同学" }, recognition_mode: "demo" }
          );
        }
        return jsonResponse({});
      })
    );
  });

  test("renders home dashboard without demo badge or global add button", async () => {
    render(<App />);

    expect(await screen.findByText("欢迎回家")).toBeInTheDocument();
    expect(screen.queryByText("演示模式")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "添加" })).not.toBeInTheDocument();
    expect(screen.getByText("26.5°C")).toBeInTheDocument();
    expect(screen.getByText("客厅摄像头 · 实时")).toBeInTheDocument();
  });

  test("auth starts from login, links to register, and profile opens from avatar after login", async () => {
    render(<App />);
    const user = userEvent.setup();

    expect(await screen.findByRole("dialog", { name: "登录" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "资料" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "没有账号？注册" }));
    expect(screen.getByRole("dialog", { name: "注册账号" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "已有账号？返回登录" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "已有账号？返回登录" }));
    await user.type(screen.getByLabelText("登录账号"), "an");
    await user.type(screen.getByLabelText("登录密码"), "123456");
    await user.click(screen.getByRole("button", { name: "登录" }));

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "登录" })).not.toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "登录和个人信息" }));
    expect(await screen.findByRole("dialog", { name: "个人信息" })).toBeInTheDocument();
    expect(screen.getByLabelText("资料姓名")).toHaveValue("安");

    await waitFor(() => {
      expect(
        vi.mocked(fetch).mock.calls.some(([input, init]) => {
          if (!String(input).includes("/api/dashboard/summary")) return false;
          const headers = init?.headers as Record<string, string> | undefined;
          return headers?.["X-User-Id"] === "user-an";
        })
      ).toBe(true);
    });
  });

  test("notification bell opens a notification center", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "通知" }));

    expect(screen.getByText("通知中心")).toBeInTheDocument();
    expect(screen.getByText("未授权人员尝试进入")).toBeInTheDocument();
    expect(screen.getByText("设备离线提醒")).toBeInTheDocument();
  });

  test("camera card opens face whitelist and object recognition panels", async () => {
    const stop = vi.fn();
    const getUserMedia = vi.fn(async () => ({
      getTracks: () => [{ stop }]
    }));
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia }
    });
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "查看客厅摄像头" }));

    expect(await screen.findByRole("dialog", { name: "摄像头识别中心" })).toBeInTheDocument();
    expect(getUserMedia).toHaveBeenCalledWith({ video: true, audio: false });
    expect(await screen.findByText("本机摄像头已连接，可用于白名单人脸识别")).toBeInTheDocument();
    expect(screen.getByLabelText("本机摄像头预览")).toBeInTheDocument();
    expect(screen.getByLabelText("人脸识别白名单")).toBeInTheDocument();
    expect(screen.getByLabelText("物体照片识别")).toBeInTheDocument();
    expect(screen.getByText("/api/hardware/image")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "关闭摄像头预览" }));

    expect(stop).toHaveBeenCalled();
    expect(screen.queryByRole("dialog", { name: "摄像头识别中心" })).not.toBeInTheDocument();
  });

  test("camera modal can identify a face from the live camera", async () => {
    const getUserMedia = vi.fn(async () => ({
      getTracks: () => [{ stop: vi.fn() }]
    }));
    HTMLCanvasElement.prototype.toBlob = vi.fn((callback) => {
      callback(new Blob(["camera frame"], { type: "image/jpeg" }));
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia }
    });
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "查看客厅摄像头" }));
    await user.click(await screen.findByRole("button", { name: "识别摄像头中的人" }));

    expect(await screen.findByText("识别通过：王同学（连续 8 帧高置信度）")).toBeInTheDocument();
    const identifyCalls = vi.mocked(fetch).mock.calls.filter(([input]) => String(input).includes("/api/recognition/faces/identify"));
    expect(identifyCalls).toHaveLength(8);
    identifyCalls.forEach((call) => {
      expect(call[1]).toMatchObject({ method: "POST", body: expect.any(FormData) });
    });
  });

  test("camera modal can upload an object photo for fire-safety and drone recognition", async () => {
    const getUserMedia = vi.fn(async () => ({
      getTracks: () => [{ stop: vi.fn() }]
    }));
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia }
    });
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "查看客厅摄像头" }));
    const uploadInput = within(screen.getByLabelText("物体照片识别")).getByLabelText("上传照片识别");
    await user.upload(uploadInput, new File(["fire object"], "fire_extinguisher.jpg", { type: "image/jpeg" }));

    expect(await screen.findByText("物体识别结果：灭火器")).toBeInTheDocument();
    const objectCall = vi.mocked(fetch).mock.calls.find(([input]) => String(input).includes("/api/recognition/analyze-image"));
    expect(objectCall).toBeTruthy();
    const body = objectCall?.[1]?.body as FormData;
    expect(objectCall?.[1]).toMatchObject({ method: "POST" });
    expect(body.get("camera_id")).toBe("object-upload-camera");
    expect(body.get("image")).toBeInstanceOf(File);
  });
  test("home device cards expose aligned switch buttons and create commands", async () => {
    render(<App />);
    const user = userEvent.setup();

    await screen.findByText("常用设备");
    const lightCard = screen.getByLabelText("客厅灯设备卡片");
    const lightSwitch = within(lightCard).getByRole("button", { name: "关闭客厅灯" });

    expect(lightSwitch.querySelector(".mini-switch")).toBeInTheDocument();

    await user.click(lightSwitch);

    expect(await screen.findByText("客厅灯命令已发送")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith(
      "/api/devices/light/commands",
      expect.objectContaining({ method: "POST" })
    );
  });

  test("device control screen still creates remote light commands", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "设备" }));
    await user.click(screen.getByRole("button", { name: "关闭客厅灯" }));

    expect(await screen.findByText("客厅灯命令已发送")).toBeInTheDocument();
  });

  test("non-light device cards open a secondary detail page and create commands", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "设备" }));
    await user.click(screen.getByRole("button", { name: "空调详情" }));

    expect(screen.getByText("设备控制")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "空调" })).toBeInTheDocument();
    expect(document.querySelector(".dark-device-panel")).toBeInTheDocument();
    expect(document.querySelector(".control-card.device-action-card")).toBeInTheDocument();
    expect(screen.getByText("900 W")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "关闭空调" }));

    expect((await screen.findAllByText("空调命令已发送")).length).toBeGreaterThan(0);
    expect(fetch).toHaveBeenCalledWith(
      "/api/devices/ac/commands",
      expect.objectContaining({ method: "POST" })
    );
  });

  test("turning the light back on after away mode restores a useful brightness", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "离家模式" }));
    await user.click(screen.getByRole("button", { name: "设备" }));
    await user.click(screen.getByRole("button", { name: "开启客厅灯" }));

    await screen.findByText("客厅灯命令已发送");
    const lightCommandCalls = vi.mocked(fetch).mock.calls.filter(([input]) => String(input).includes("/api/devices/light/commands"));
    const latestBody = JSON.parse(String(lightCommandCalls.at(-1)?.[1]?.body));

    expect(latestBody).toMatchObject({ action: "on", value: 80 });
  });

  test("brightness swatches update the light brightness with preset values", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "设备" }));
    expect(screen.queryByRole("slider", { name: "拖拽调整亮度" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "客厅灯详情" }));
    await user.click(screen.getByRole("button", { name: "设置亮度 20%" }));

    expect(screen.getByText("20%")).toBeInTheDocument();
    const lightCommandCalls = vi.mocked(fetch).mock.calls.filter(([input]) => String(input).includes("/api/devices/light/commands"));
    const latestBody = JSON.parse(String(lightCommandCalls.at(-1)?.[1]?.body));

    expect(latestBody).toMatchObject({ action: "on", value: 20 });
  });

  test("dragging the brightness ring changes the light brightness", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "设备" }));
    await user.click(screen.getByRole("button", { name: "客厅灯详情" }));
    const ring = screen.getByRole("slider", { name: "拖拽调整亮度" });
    vi.spyOn(ring, "getBoundingClientRect").mockReturnValue({
      x: 0,
      y: 0,
      left: 0,
      top: 0,
      right: 200,
      bottom: 200,
      width: 200,
      height: 200,
      toJSON: () => ({})
    } as DOMRect);

    fireEvent.pointerDown(ring, { clientX: 100, clientY: 200 });

    expect(screen.getByText("50%")).toBeInTheDocument();
  });

  test("schedule settings can add toggle and delete a timer", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "设备" }));
    await user.click(screen.getByRole("button", { name: "客厅灯详情" }));
    await user.click(screen.getByRole("button", { name: "添加定时" }));

    expect(screen.getByText("新增定时")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "保存定时" }));

    expect(screen.getByText("每天 22:30 - 23:00")).toBeInTheDocument();
    expect(screen.getByText("开启 · 20%")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "关闭 22:30 定时" }));
    expect(screen.getByText("已关闭 · 20%")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "删除 22:30 定时" }));
    expect(screen.queryByText("每天 22:30 - 23:00")).not.toBeInTheDocument();
  });

  test("face access card updates the camera decision state when rejecting", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "安防" }));
    expect(screen.getByAltText("门口摄像头实时画面")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "通过" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "拒绝" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "询问" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "拒绝" }));

    expect(await screen.findByText("认证拒绝")).toBeInTheDocument();
    expect(screen.getByText("未授权人员已拒绝进入")).toBeInTheDocument();
    expect(screen.getByText("认证失败：未授权人员")).toBeInTheDocument();
    expect(screen.queryByText("张同学 · 入户门已开启")).not.toBeInTheDocument();
  });

  test("camera modal can enroll and identify the current face through the real image APIs", async () => {
    const getUserMedia = vi.fn(async () => ({
      getTracks: () => [{ stop: vi.fn() }]
    }));
    HTMLCanvasElement.prototype.toBlob = vi.fn((callback) => {
      callback(new Blob(["camera frame"], { type: "image/jpeg" }));
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia }
    });
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "查看客厅摄像头" }));
    const [nameInput, tokenInput] = screen.getAllByRole("textbox");
    await user.clear(nameInput);
    await user.type(nameInput, "王同学");
    await user.clear(tokenInput);
    await user.type(tokenInput, "wang");
    await user.click(screen.getByRole("button", { name: "添加当前人脸到白名单" }));

    expect(await screen.findByText("已添加白名单：王同学")).toBeInTheDocument();
    const enrollCall = vi.mocked(fetch).mock.calls.find(([input]) => String(input).includes("/api/recognition/faces/enroll"));
    expect(enrollCall).toBeTruthy();
    expect(enrollCall?.[1]).toMatchObject({ method: "POST", body: expect.any(FormData) });
    const enrollBody = enrollCall?.[1]?.body as FormData;
    expect(enrollBody.get("name")).toBe("王同学");
    expect(enrollBody.get("face_token")).toBe("wang");
    expect(enrollBody.get("authorized")).toBe("true");
    expect(enrollBody.get("camera_id")).toBe("local-browser-camera");
    expect(enrollBody.getAll("images")).toHaveLength(5);
    expect(enrollBody.getAll("images")[0]).toBeInstanceOf(Blob);

    await user.click(screen.getByRole("button", { name: "识别摄像头中的人" }));

    expect(await screen.findByText("识别通过：王同学（连续 8 帧高置信度）")).toBeInTheDocument();
    const identifyCalls = vi.mocked(fetch).mock.calls.filter(([input]) => String(input).includes("/api/recognition/faces/identify"));
    expect(identifyCalls).toHaveLength(8);
    const identifyBody = identifyCalls.at(-1)?.[1]?.body as FormData;
    expect(identifyBody.get("camera_id")).toBe("local-browser-camera");
    expect(identifyBody.get("face_token")).toBeNull();
    expect(identifyBody.get("image")).toBeInstanceOf(Blob);
  });

  test("security page uses modals for resident management face upload and object recognition", async () => {
    const getUserMedia = vi.fn(async () => ({
      getTracks: () => [{ stop: vi.fn() }]
    }));
    HTMLCanvasElement.prototype.toBlob = vi.fn((callback) => {
      callback(new Blob(["camera frame"], { type: "image/jpeg" }));
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia }
    });
    render(<App />);
    const user = userEvent.setup();
    const tooManyResidentFiles = Array.from({ length: 6 }, (_, index) => new File([`resident-extra-${index}`], `wang-extra-${index}.jpg`, { type: "image/jpeg" }));
    const cameraResidentPhoto = new File(["camera-resident"], "camera-resident.jpg", { type: "image/jpeg" });
    const residentFiles = Array.from({ length: 5 }, (_, index) => new File([`resident-${index}`], `wang-profile-${index}.jpg`, { type: "image/jpeg" }));
    const hydrantFile = new File(["hydrant"], "fire-hydrant.jpg", { type: "image/jpeg" });
    const droneFile = new File(["drone"], "yard-drone.jpg", { type: "image/jpeg" });

    await user.click(await screen.findByRole("button", { name: "安防" }));
    expect(screen.getByRole("button", { name: "添加住户" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "信息管理" })).toBeInTheDocument();
    expect(screen.getByText("无人机识别")).toBeInTheDocument();
    expect(screen.getByText("消防栓识别")).toBeInTheDocument();
    expect(screen.queryByText("车辆")).not.toBeInTheDocument();
    expect(screen.queryByText("灯泡")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "拍照识别" }));
    expect(screen.getByRole("dialog", { name: "实时人脸识别" })).toBeInTheDocument();
    expect(screen.getByLabelText("门口摄像头实时人脸识别画面")).toHaveAttribute("data-unmirror", "true");
    await user.click(screen.getByRole("button", { name: "开始实时识别" }));
    expect(await screen.findByText("识别通过：王同学（连续 8 帧高置信度）")).toBeInTheDocument();
    const identifyCalls = vi.mocked(fetch).mock.calls.filter(([input]) => String(input).includes("/api/recognition/faces/identify"));
    expect(identifyCalls).toHaveLength(8);
    const latestIdentifyBody = identifyCalls.at(-1)?.[1]?.body as FormData;
    expect(latestIdentifyBody.get("camera_id")).toBe("door-camera-live");
    expect(latestIdentifyBody.get("image")).toBeInstanceOf(Blob);
    expect(latestIdentifyBody.get("face_token")).toBeNull();
    await user.click(screen.getByRole("button", { name: "关闭实时人脸识别" }));

    await user.click(screen.getByRole("button", { name: "添加住户" }));
    expect(screen.getByRole("dialog", { name: "添加住户" })).toBeInTheDocument();
    await user.upload(screen.getByLabelText("从相册选择五张住户照片"), tooManyResidentFiles);
    expect(screen.getByText("相册必须一次选择正好 5 张，当前 6 张")).toBeInTheDocument();
    await user.upload(screen.getByLabelText("拍照添加住户照片"), cameraResidentPhoto);
    expect(screen.getByText("已选择 1/5 张")).toBeInTheDocument();
    await user.upload(screen.getByLabelText("从相册选择五张住户照片"), residentFiles);
    expect(screen.getByText("已选择 5/5 张")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("住户姓名"));
    await user.type(screen.getByLabelText("住户姓名"), "王同学");
    await user.selectOptions(screen.getByLabelText("性别"), "女");
    await user.clear(screen.getByLabelText("手机号"));
    await user.type(screen.getByLabelText("手机号"), "13800138000");
    await user.click(screen.getByRole("button", { name: "保存住户" }));

    expect(await screen.findByText("已添加住户：王同学")).toBeInTheDocument();
    const enrollCall = vi.mocked(fetch).mock.calls.find(([input]) => String(input).includes("/api/recognition/faces/enroll"));
    const enrollBody = enrollCall?.[1]?.body as FormData;
    expect(enrollBody.get("name")).toBe("王同学");
    expect(enrollBody.get("gender")).toBe("女");
    expect(enrollBody.get("phone")).toBe("13800138000");
    expect(enrollBody.getAll("images")).toHaveLength(5);
    expect(enrollBody.getAll("images")[0]).toBeInstanceOf(File);
    await user.click(screen.getByRole("button", { name: "关闭添加住户" }));

    await user.click(screen.getByRole("button", { name: "信息管理" }));
    const memberDialog = screen.getByRole("dialog", { name: "住户信息管理" });
    expect(memberDialog).toBeInTheDocument();
    expect(await within(memberDialog).findByText("王同学")).toBeInTheDocument();
    expect(within(memberDialog).getByText("女 · 13800138000")).toBeInTheDocument();
    expect(within(memberDialog).queryByText("张同学")).not.toBeInTheDocument();
    expect(within(memberDialog).queryByText("李同学")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "关闭住户信息管理" }));

    await user.click(screen.getByRole("button", { name: "消防栓识别" }));
    expect(screen.getByRole("dialog", { name: "消防栓识别" })).toBeInTheDocument();
    await user.upload(screen.getByLabelText("选择消防栓照片"), hydrantFile);
    await user.click(screen.getByRole("button", { name: "开始识别消防栓" }));
    expect(await screen.findByText("识别结果：消防栓 93%")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "关闭消防栓识别" }));

    await user.click(screen.getByRole("button", { name: "无人机识别" }));
    expect(screen.getByRole("dialog", { name: "无人机识别" })).toBeInTheDocument();
    await user.upload(screen.getByLabelText("选择无人机照片"), droneFile);
    await user.click(screen.getByRole("button", { name: "开始识别无人机" }));
    expect(await screen.findByText("识别结果：无人机 92%")).toBeInTheDocument();
  });

  test("statistics day week month tabs request and render the selected range", async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "统计" }));
    await user.click(screen.getByRole("button", { name: "周" }));

    await waitFor(() => expect(screen.getByText("36.4 kWh")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "周" })).toHaveAttribute("aria-pressed", "true");
    expect(fetch).toHaveBeenCalledWith("/api/stats/summary?range=week&date=2026-W28", { headers: {} });

    await user.click(screen.getByRole("button", { name: "月" }));
    await waitFor(() => expect(screen.getByText("54.6 kWh")).toBeInTheDocument());
    expect(fetch).toHaveBeenCalledWith("/api/stats/summary?range=month&date=2026-07", { headers: {} });
  });
});

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body
  } as Response;
}
