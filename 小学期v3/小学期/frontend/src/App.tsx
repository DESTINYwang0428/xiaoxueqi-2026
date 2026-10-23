import { useEffect, useMemo, useRef, useState, type CSSProperties, type ChangeEvent, type PointerEvent, type ReactNode } from "react";
import {
  AirVent,
  BarChart3,
  Bell,
  Camera,
  ChevronRight,
  Clock,
  DoorOpen,
  Fan,
  Film,
  Home,
  Leaf,
  Lightbulb,
  Lock,
  LogOut,
  Moon,
  Power,
  Settings,
  ShieldCheck,
  Sun,
  Thermometer,
  UserCheck,
  UserRound,
  X,
  Zap
} from "lucide-react";

import {
  addDevice,
  analyzeCameraImage,
  deleteDevice,
  deleteMember,
  enrollFaceSample,
  getDashboard,
  getMembers,
  getStats,
  identifyFaceImage,
  loginUser,
  registerUser,
  sendDeviceCommand,
  setApiUserId,
  updateProfile
} from "./api";
import { fallbackDashboard, fallbackStats } from "./seed";
import type { DashboardSummary, Device, EventItem, Member, StatsSummary, UserProfile } from "./types";
import "./styles.css";

type Tab = "home" | "devices" | "security" | "stats";
type StatsRange = "day" | "week" | "month";
type RoomId = "living" | "bedroom" | "kitchen";
type SecurityDetail = "face-upload" | "resident" | "members" | "events" | "drone" | "fire_hydrant" | null;
type FaceDecision = "pending" | "approved" | "rejected" | "calling";
type LightSchedule = {
  id: string;
  start: string;
  end: string;
  brightness: number;
  enabled: boolean;
};

const brightnessPresets = [
  { value: 20, color: "#e5e1d7" },
  { value: 40, color: "#c7eee8" },
  { value: 60, color: "#72dccf" },
  { value: 80, color: "#111111" },
  { value: 100, color: "#f1d7a6" }
];

const recognitionLabelNames: Record<string, string> = {
  person: "人物",
  drone: "无人机",
  fire_extinguisher: "灭火器",
  fire_hydrant: "消防栓",
  light_bulb: "灯泡"
};

const objectUploadLabels = new Set(["drone", "fire_extinguisher", "fire_hydrant"]);
const faceEnrollmentPhotoCount = 5;
const faceScanRequiredStreak = 8;
const faceScanMinConfidence = 0.75;
const faceScanMaxAttempts = 24;
const faceScanIntervalMs = 120;
const userStorageKey = "smart-home-current-user";

const defaultLightSchedules: LightSchedule[] = [
  { id: "evening", start: "19:00", end: "23:00", brightness: 80, enabled: true },
  { id: "morning", start: "07:00", end: "08:30", brightness: 40, enabled: true }
];

const homeRoomCards: Array<{ id: RoomId; name: string; title: string; devices: string; image: string }> = [
  { id: "living", name: "客厅", title: "Living Room", devices: "6 devices", image: "/assets/room-living-generated.jpg" },
  { id: "bedroom", name: "卧室", title: "Bedroom", devices: "4 devices", image: "/assets/room-bedroom-generated.jpg" },
  { id: "kitchen", name: "厨房", title: "Kitchen", devices: "4 devices", image: "/assets/room-kitchen-generated.jpg" }
];

const deviceAssetByType: Record<string, string> = {
  light: "/assets/device-lamp-fit.png",
  fan: "/assets/device-fan-fit.png",
  ac: "/assets/device-ac-fit.png",
  camera: "/assets/device-camera-fit.png",
  door: "/assets/device-door-lock-fit.png",
  window: "/assets/device-window-sensor-fit.png",
  temperature: "/assets/device-temp-sensor-fit.png",
  speaker: "/assets/device-speaker-clock-fit.png"
};

const deviceOrder = ["light", "fan", "ac", "camera", "door", "window"];

const deviceTypeOptions = [
  { type: "light", label: "灯", defaultName: "智能台灯", power_watts: 30, brightness: 80 },
  { type: "fan", label: "风扇", defaultName: "循环风扇", power_watts: 45, brightness: null },
  { type: "ac", label: "空调", defaultName: "智能空调", power_watts: 800, brightness: null },
  { type: "camera", label: "摄像头", defaultName: "安防摄像头", power_watts: 8, brightness: null },
  { type: "door", label: "门锁", defaultName: "入户门", power_watts: 6, brightness: null },
  { type: "window", label: "窗户", defaultName: "窗户传感器", power_watts: 3, brightness: null }
];

const deviceIconByType: Record<string, typeof Home> = {
  light: Lightbulb,
  fan: Fan,
  ac: AirVent,
  camera: Camera,
  door: DoorOpen,
  window: DoorOpen
};

const navItems: Array<{ id: Tab; label: string; icon: typeof Home }> = [
  { id: "home", label: "首页", icon: Home },
  { id: "devices", label: "设备", icon: Lightbulb },
  { id: "security", label: "安防", icon: ShieldCheck },
  { id: "stats", label: "统计", icon: BarChart3 }
];

const roomTiles = [
  { name: "客厅", devices: "6 台设备", className: "living-room" },
  { name: "卧室", devices: "4 台设备", className: "bedroom" },
  { name: "厨房", devices: "3 台设备", className: "kitchen" }
];

const faceDecisionCopy: Record<FaceDecision, {
  title: string;
  detail: string;
  tone: "pending" | "success" | "warning" | "info";
}> = {
  pending: {
    title: "待处理访客",
    detail: "门口摄像头捕获到访客，请确认是否放行。",
    tone: "pending"
  },
  approved: {
    title: "认证通过",
    detail: "访客已通过，入户门已开启。",
    tone: "success"
  },
  rejected: {
    title: "认证拒绝",
    detail: "未授权人员已拒绝进入",
    tone: "warning"
  },
  calling: {
    title: "通话询问中",
    detail: "正在呼叫门口访客确认身份。",
    tone: "info"
  }
};

const objectDetails: Record<"drone" | "fire_hydrant", {
  title: string;
  camera: string;
  confidence: string;
  action: string;
}> = {
  drone: {
    title: "无人机识别详情",
    camera: "院外摄像头 · 置信度 88%",
    confidence: "识别到 1 架低空无人机",
    action: "系统记录巡检事件，可作为异常靠近提醒"
  },
  fire_hydrant: {
    title: "消防栓识别详情",
    camera: "走廊摄像头 · 置信度 94%",
    confidence: "识别到消防栓/灭火器在位",
    action: "用于消防物资巡检展示"
  }
};

export default function App() {
  const [activeTab, setActiveTab] = useState<Tab>("home");
  const [dashboard, setDashboard] = useState<DashboardSummary>(fallbackDashboard);
  const [stats, setStats] = useState<StatsSummary>(fallbackStats);
  const [statsRange, setStatsRange] = useState<StatsRange>("day");
  const [commandMessage, setCommandMessage] = useState("");
  const [faceMessage, setFaceMessage] = useState("");
  const [securityDetail, setSecurityDetail] = useState<SecurityDetail>(null);
  const [cameraDetailOpen, setCameraDetailOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [selectedRoomId, setSelectedRoomId] = useState<RoomId>("living");
  const [statsDates, setStatsDates] = useState<Record<StatsRange, string>>(() => makeInitialStatsDates());
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(() => loadStoredUser());
  const [authOpen, setAuthOpen] = useState(() => !loadStoredUser());
  const selectedStatsDate = statsDates[statsRange];

  useEffect(() => {
    setApiUserId(currentUser?.id ?? "");
    if (currentUser) {
      window.localStorage.setItem(userStorageKey, JSON.stringify(currentUser));
    } else {
      window.localStorage.removeItem(userStorageKey);
    }
  }, [currentUser]);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const [dashboardData, statsData] = await Promise.all([getDashboard(), getStats("day", statsDates.day)]);
        if (!cancelled) {
          setDashboard(dashboardData);
          setStats(statsData);
        }
      } catch {
        if (!cancelled) {
          setDashboard(fallbackDashboard);
          setStats(fallbackStats);
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [currentUser?.id, statsDates.day]);

  const devices = dashboard.devices;
  const light = devices.light;

  async function handleDeviceToggle(deviceId: string) {
    const device = dashboard.devices[deviceId];
    if (!device) return;
    if (device.type === "camera") {
      setCameraDetailOpen(true);
      return;
    }

    const nextAction = isDeviceActive(device) ? "off" : "on";
    const currentBrightness = device.brightness ?? 0;
    const nextBrightness =
      device.type === "light"
        ? nextAction === "on"
          ? currentBrightness > 0
            ? currentBrightness
            : 80
          : 0
        : null;

    try {
      await sendDeviceCommand(deviceId, nextAction, nextBrightness ?? undefined);
      setCommandMessage(`${device.name}命令已发送`);
    } catch {
      setCommandMessage(`演示模式：${device.name}命令已发送`);
    }

    setDashboard((current) => ({
      ...current,
      devices: {
        ...current.devices,
        [deviceId]: {
          ...current.devices[deviceId],
          status: nextAction,
          brightness: nextBrightness ?? current.devices[deviceId].brightness
        }
      },
      home_status: {
        ...current.home_status,
        ...(deviceId === "light" ? { light: nextAction, light_brightness: nextBrightness ?? 0 } : {}),
        ...(deviceId === "fan" ? { fan: nextAction } : {})
      }
    }));
  }

  async function handleLightToggle() {
    await handleDeviceToggle("light");
  }

  async function handleBrightnessChange(value: number) {
    const nextBrightness = clampBrightness(value);
    setDashboard((current) => ({
      ...current,
      devices: {
        ...current.devices,
        light: {
          ...current.devices.light,
          status: "on",
          brightness: nextBrightness
        }
      },
      home_status: {
        ...current.home_status,
        light: "on",
        light_brightness: nextBrightness
      }
    }));

    try {
      await sendDeviceCommand("light", "on", nextBrightness);
      setCommandMessage(`亮度已调整到 ${nextBrightness}%`);
    } catch {
      setCommandMessage(`演示模式：亮度已调整到 ${nextBrightness}%`);
    }
  }

  async function handleScene(scene: "away" | "home" | "movie" | "sleep") {
    const sceneMap = {
      away: { label: "离家模式", event: "已关闭灯光和空调，安防监控增强。", updates: { light: "off", ac: "off", fan: "off" } },
      home: { label: "回家模式", event: "已打开客厅灯，并根据温度准备风扇。", updates: { light: "on", ac: "on", fan: "off" } },
      movie: { label: "观影模式", event: "客厅灯切换到 35% 亮度，窗帘保持关闭。", updates: { light: "on", ac: "on", fan: "off" } },
      sleep: { label: "睡眠模式", event: "灯光关闭，空调保持舒适温度。", updates: { light: "off", ac: "on", fan: "off" } }
    }[scene];

    const newEvent = makeEvent("automation", sceneMap.label, sceneMap.event, "info");
    setDashboard((current) => ({
      ...current,
      devices: {
        ...current.devices,
        light: {
          ...current.devices.light,
          status: sceneMap.updates.light,
          brightness: sceneMap.updates.light === "on" ? scene === "movie" ? 35 : 80 : 0
        },
        ac: { ...current.devices.ac, status: sceneMap.updates.ac },
        fan: { ...current.devices.fan, status: sceneMap.updates.fan }
      },
      home_status: {
        ...current.home_status,
        light: sceneMap.updates.light,
        light_brightness: sceneMap.updates.light === "on" ? scene === "movie" ? 35 : 80 : 0,
        fan: sceneMap.updates.fan
      },
      events: [newEvent, ...current.events]
    }));
    setCommandMessage(`${sceneMap.label}已执行`);
  }

  async function handleFaceDecision(decision: FaceDecision) {
    if (decision === "approved") {
      setFaceMessage("认证成功：访客已通过");
      appendEvent(makeEvent("access", "人脸识别放行", "访客通过，入户门已开启。", "success"));
      return;
    }

    if (decision === "rejected") {
      setFaceMessage("认证失败：未授权人员");
      appendEvent(makeEvent("security", "未授权人员尝试进入", "陌生人认证失败，系统已记录告警。", "warning"));
      return;
    }

    setFaceMessage("已发起通话询问");
    appendEvent(makeEvent("security", "访客通话询问", "正在呼叫门口访客确认身份。", "info"));
  }

  function appendEvent(event: EventItem) {
    setDashboard((current) => ({ ...current, events: [event, ...current.events] }));
  }

  function handleRoomOpen(roomId: RoomId) {
    setSelectedRoomId(roomId);
    setActiveTab("devices");
  }

  async function handleAddDevice(roomName: string, type: string, name: string) {
    const option = deviceTypeOptions.find((item) => item.type === type) ?? deviceTypeOptions[0];
    const fallbackDevice: Device = {
      id: `${roomName}-${type}-${Date.now()}`,
      name: name.trim() || option.defaultName,
      type,
      room: roomName,
      status: "off",
      brightness: option.brightness,
      power_watts: option.power_watts
    };
    try {
      const response = await addDevice(fallbackDevice);
      const device = response.device ?? fallbackDevice;
      setDashboard((current) => ({ ...current, devices: { ...current.devices, [device.id]: device } }));
      setCommandMessage(`${device.name}已添加`);
    } catch {
      setDashboard((current) => ({ ...current, devices: { ...current.devices, [fallbackDevice.id]: fallbackDevice } }));
      setCommandMessage(`演示模式：${fallbackDevice.name}已添加`);
    }
  }

  async function handleDeleteDevice(deviceId: string) {
    const device = dashboard.devices[deviceId];
    if (!device) return;
    try {
      await deleteDevice(deviceId);
    } catch {
      // 演示模式下仍允许前端完成删除闭环。
    }
    setDashboard((current) => {
      const nextDevices = { ...current.devices };
      delete nextDevices[deviceId];
      return { ...current, devices: nextDevices };
    });
    setCommandMessage(`${device.name}已删除`);
  }

  async function handleStatsRange(nextRange: StatsRange) {
    setStatsRange(nextRange);
    const nextDate = statsDates[nextRange];
    try {
      const nextStats = await getStats(nextRange, nextDate);
      setStats(nextStats);
    } catch {
      setStats(makeFallbackStats(nextRange));
    }
  }

  async function handleStatsDateChange(nextDate: string) {
    setStatsDates((current) => ({ ...current, [statsRange]: nextDate }));
    try {
      const nextStats = await getStats(statsRange, nextDate);
      setStats(nextStats);
    } catch {
      setStats(makeFallbackStats(statsRange));
    }
  }

  return (
    <main className="app-shell">
      <div className={`phone-frame ${activeTab === "home" ? "home-reference-mode" : ""}`}>
        <TopBar
          currentUser={currentUser}
          notificationsOpen={notificationsOpen}
          onOpenProfile={() => setAuthOpen(true)}
          onToggleNotifications={() => setNotificationsOpen((open) => !open)}
        />
        <div className="screen-content">
          {activeTab === "home" && (
            <HomeScreen
              dashboard={dashboard}
              commandMessage={commandMessage}
              cameraDetailOpen={cameraDetailOpen}
              onCloseCameraDetail={() => setCameraDetailOpen(false)}
              onDeviceToggle={handleDeviceToggle}
              onRoomOpen={handleRoomOpen}
              onScene={handleScene}
              onTabChange={setActiveTab}
            />
          )}
          {activeTab === "devices" && (
            <DeviceScreen
              devices={devices}
              light={light}
              commandMessage={commandMessage}
              selectedRoomId={selectedRoomId}
              onAddDevice={handleAddDevice}
              onBrightnessChange={handleBrightnessChange}
              onDeleteDevice={handleDeleteDevice}
              onDeviceToggle={handleDeviceToggle}
              onLightToggle={handleLightToggle}
              onRoomChange={setSelectedRoomId}
            />
          )}
          {activeTab === "security" && (
            <SecurityScreen
              detail={securityDetail}
              events={dashboard.events}
              faceMessage={faceMessage}
              onCloseDetail={() => setSecurityDetail(null)}
              onFaceDecision={handleFaceDecision}
              onOpenDetail={setSecurityDetail}
            />
          )}
          {activeTab === "stats" && (
            <StatsScreen
              stats={stats}
              activeRange={statsRange}
              selectedDate={selectedStatsDate}
              onDateChange={handleStatsDateChange}
              onRangeChange={handleStatsRange}
            />
          )}
        </div>
        <BottomNav activeTab={activeTab} onChange={setActiveTab} />
        {authOpen && (
          <AuthProfileModal
            currentUser={currentUser}
            onAuthenticated={setCurrentUser}
            onLogout={() => setCurrentUser(null)}
            onClose={() => setAuthOpen(false)}
          />
        )}
      </div>
    </main>
  );
}

function TopBar({
  currentUser,
  notificationsOpen,
  onOpenProfile,
  onToggleNotifications
}: {
  currentUser: UserProfile | null;
  notificationsOpen: boolean;
  onOpenProfile: () => void;
  onToggleNotifications: () => void;
}) {
  return (
    <header className="top-bar">
      <button className="profile-chip profile-button" aria-label="登录和个人信息" onClick={onOpenProfile}>
        {currentUser?.avatar_url ? <img className="avatar avatar-image" src={assetUrl(currentUser.avatar_url)} alt="用户头像" /> : <div className="avatar">安</div>}
        <div>
          <p className="hello">{currentUser ? currentUser.display_name : "欢迎回家"}</p>
          <p className="subtle">智能生活，安全舒适每一天</p>
        </div>
      </button>
      <div className="top-actions">
        <button className="icon-button" aria-label="通知" aria-expanded={notificationsOpen} onClick={onToggleNotifications}>
          <Bell size={18} />
          <span className="dot">3</span>
        </button>
      </div>
      {notificationsOpen && (
        <article className="notification-panel">
          <strong>通知中心</strong>
          <p>未授权人员尝试进入</p>
          <p>灭火器巡检正常</p>
          <p>设备离线提醒</p>
        </article>
      )}
    </header>
  );
}

function HomeScreen({
  dashboard,
  commandMessage,
  cameraDetailOpen,
  onCloseCameraDetail,
  onDeviceToggle,
  onRoomOpen,
  onScene,
  onTabChange
}: {
  dashboard: DashboardSummary;
  commandMessage: string;
  cameraDetailOpen: boolean;
  onCloseCameraDetail: () => void;
  onDeviceToggle: (deviceId: string) => void;
  onRoomOpen: (roomId: RoomId) => void;
  onScene: (scene: "away" | "home" | "movie" | "sleep") => void;
  onTabChange: (tab: Tab) => void;
}) {
  const status = dashboard.home_status;
  const devices = dashboard.devices;
  const [activeRoomIndex, setActiveRoomIndex] = useState(0);
  const dragStartX = useRef<number | null>(null);

  const activeRoom = homeRoomCards[activeRoomIndex];
  const stackedRooms = [1, 2].map((offset) => {
    const index = (activeRoomIndex + offset) % homeRoomCards.length;
    return { room: homeRoomCards[index], index };
  });

  function handleRoomHandleDown(event: PointerEvent<HTMLButtonElement>) {
    event.currentTarget.setPointerCapture(event.pointerId);
    dragStartX.current = event.clientX;
  }

  function handleRoomHandleUp(event: PointerEvent<HTMLButtonElement>, index: number) {
    const startX = dragStartX.current;
    dragStartX.current = null;
    if (startX === null || Math.abs(event.clientX - startX) >= 8) {
      setActiveRoomIndex(index);
    }
  }

  return (
    <section className="page-stack home-page">
      <header className="reference-home-header">
        <div>
          <h1>Hi, 安</h1>
          <p>Welcome back to your Smart House</p>
        </div>
        <div className="reference-home-avatar" aria-label="安">安</div>
      </header>

      <article className="camera-card">
        <div className="room-stack-layers" aria-label="房间卡片切换">
          {stackedRooms.map(({ room, index }, layerIndex) => (
            <div className={`room-stack-card stack-${layerIndex + 1}`} key={room.id}>
              <img src={room.image} alt="" />
              <button
                className="camera-drag-handle"
                aria-label={`拖动切换到${room.title}`}
                onPointerDown={handleRoomHandleDown}
                onPointerUp={(event) => handleRoomHandleUp(event, index)}
                onClick={() => setActiveRoomIndex(index)}
              />
            </div>
          ))}
        </div>
        <button className="camera-preview camera-preview-button" aria-label={`打开 ${activeRoom.title} 设备`} onClick={() => onRoomOpen(activeRoom.id)}>
          <img src={activeRoom.image} alt={`${activeRoom.title} 摄像头实时画面`} />
          <span className="room-hero-title">{activeRoom.title}</span>
          <span className="room-hero-pill">{activeRoom.devices}</span>
        </button>
      </article>

      {cameraDetailOpen && <CameraPreviewModal onClose={onCloseCameraDetail} />}

      <section className="reference-devices-section">
        <div className="reference-section-title">
          <h2>Devices</h2>
          <button onClick={() => onRoomOpen(activeRoom.id)}>View all</button>
        </div>
        <div className="reference-device-grid">
          <ReferenceDeviceCard title="Smart Speaker" room="Living room" image={deviceAssetByType.speaker} onClick={() => onDeviceToggle(devices.fan.id)} />
          <ReferenceDeviceCard title="Lamp" room="Bedroom" image={deviceAssetByType.light} onClick={() => onDeviceToggle(devices.light.id)} />
        </div>
      </section>

      <div className="reference-legacy-access">
        <p>{status.temperature}°C</p>
        <p>客厅摄像头 · 实时</p>
        <SectionHeading title="常用设备" />
        <div className="device-grid">
          <DeviceCard device={devices.light} icon={Lightbulb} activeColor="#12c8b7" onToggle={onDeviceToggle} />
          <DeviceCard device={devices.fan} icon={Fan} activeColor="#12c8b7" onToggle={onDeviceToggle} />
          <DeviceCard device={devices.camera} icon={Camera} activeColor="#12c8b7" onToggle={onDeviceToggle} />
          <DeviceCard device={devices.ac} icon={AirVent} activeColor="#12c8b7" onToggle={onDeviceToggle} />
        </div>
        <div className="scene-grid">
          <SceneButton icon={LogOut} label="离家模式" color="#111111" onClick={() => onScene("away")} />
          <SceneButton icon={UserRound} label="回家模式" color="#12c8b7" active onClick={() => onScene("home")} />
          <SceneButton icon={Film} label="观影模式" color="#8f938f" onClick={() => onScene("movie")} />
          <SceneButton icon={Moon} label="睡眠模式" color="#8f938f" onClick={() => onScene("sleep")} />
        </div>
        {commandMessage && <div className="toast">{commandMessage}</div>}
      </div>
    </section>
  );
}

function ReferenceDeviceCard({
  title,
  room,
  image,
  dark = false,
  onClick
}: {
  title: string;
  room: string;
  image: string;
  dark?: boolean;
  onClick: () => void;
}) {
  return (
    <button className={`reference-device-card ${dark ? "dark" : ""}`} aria-label={`${title} ${room}`} onClick={onClick}>
      <span>
        <strong>{title}</strong>
        <small>{room}</small>
      </span>
      <img src={image} alt="" />
    </button>
  );
}

function CameraPreviewModal({ onClose }: { onClose: () => void }) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [status, setStatus] = useState("正在连接本机摄像头...");
  const [faceName, setFaceName] = useState("张同学");
  const [faceToken, setFaceToken] = useState("zhang");
  const [faceResult, setFaceResult] = useState("");
  const [objectResult, setObjectResult] = useState("");
  const [isFaceBusy, setIsFaceBusy] = useState(false);
  const [isObjectBusy, setIsObjectBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function startLocalCamera() {
      if (!window.isSecureContext && window.location.hostname !== "localhost" && window.location.hostname !== "127.0.0.1") {
        setStatus("局域网 HTTP 会限制实时摄像头；请用本机 localhost 或 HTTPS 调用");
        return;
      }

      if (!navigator.mediaDevices?.getUserMedia) {
        setStatus("当前浏览器不支持本机摄像头调用");
        return;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
        setStatus("本机摄像头已连接，可用于白名单人脸识别");
      } catch {
        setStatus("本机摄像头暂不可用，请检查浏览器权限或改用 localhost/HTTPS");
      }
    }

    startLocalCamera();

    return () => {
      cancelled = true;
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  async function enrollCurrentFace() {
    setIsFaceBusy(true);
    setFaceResult("正在添加白名单...");
    try {
      const frame = await captureVideoFrame(videoRef.current);
      const result = await enrollFaceSample({
        images: [frame, frame, frame, frame, frame],
        name: faceName,
        faceToken,
        cameraId: "local-browser-camera"
      });
      setFaceResult(`已添加白名单：${result.member?.name ?? faceName}`);
    } catch {
      setFaceResult("添加失败：请检查摄像头权限或后端服务");
    } finally {
      setIsFaceBusy(false);
    }
  }

  async function identifyCurrentFace() {
    setIsFaceBusy(true);
    setFaceResult(`正在连续识别人脸：0/${faceScanRequiredStreak}`);
    try {
      const message = await scanLiveFaceFrames({
        video: videoRef.current,
        cameraId: "local-browser-camera",
        onProgress: ({ streak, memberName, confidence }) => {
          const confidenceText = Math.round(confidence * 100);
          setFaceResult(`连续识别中：${memberName} ${streak}/${faceScanRequiredStreak}（${confidenceText}%）`);
        }
      });
      setFaceResult(message);
    } catch {
      setFaceResult(`识别失败：未达到连续 ${faceScanRequiredStreak} 帧高置信度，请调整光线或角度后重试`);
    } finally {
      setIsFaceBusy(false);
    }
  }

  async function analyzeUploadedObject(event: ChangeEvent<HTMLInputElement>) {
    const image = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!image) {
      return;
    }

    setIsObjectBusy(true);
    setObjectResult("正在识别消防栓/灭火器或无人机...");
    try {
      const result = await analyzeCameraImage(image, "object-upload-camera");
      const labels = (result.recognitions ?? [])
        .map((item: { label: string }) => item.label)
        .filter((label: string) => objectUploadLabels.has(label))
        .map((label: string) => recognitionLabelNames[label] ?? label);
      setObjectResult(labels.length > 0 ? `物体识别结果：${labels.join("、")}` : "物体识别结果：未发现消防栓/灭火器或无人机");
    } catch {
      setObjectResult("物体识别失败：请检查后端服务或重新选择图片");
    } finally {
      setIsObjectBusy(false);
    }
  }

  return (
    <div className="camera-modal-backdrop">
      <article className="camera-modal" role="dialog" aria-modal="true" aria-label="摄像头识别中心">
        <div className="camera-modal-top">
          <div>
            <strong>摄像头识别中心</strong>
            <span>{status}</span>
          </div>
          <button aria-label="关闭摄像头预览" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <section className="camera-feature-panel" aria-label="人脸识别白名单">
          <div className="camera-panel-heading">
            <strong>人脸识别白名单</strong>
            <span>当前为 demo/token 流程，后续替换真实人脸模型</span>
          </div>
          <div className="camera-live-frame">
            <video ref={videoRef} aria-label="本机摄像头预览" autoPlay muted playsInline />
            <span>local-browser-camera</span>
          </div>
          <div className="face-whitelist-fields">
            <label>
              <span>姓名</span>
              <input value={faceName} onChange={(event) => setFaceName(event.target.value)} />
            </label>
            <label>
              <span>白名单 token</span>
              <input value={faceToken} onChange={(event) => setFaceToken(event.target.value)} />
            </label>
          </div>
          <div className="camera-action-row">
            <button onClick={enrollCurrentFace} disabled={isFaceBusy}>
              添加当前人脸到白名单
            </button>
            <button onClick={identifyCurrentFace} disabled={isFaceBusy}>
              识别摄像头中的人
            </button>
            {faceResult && <p>{faceResult}</p>}
          </div>
        </section>

        <section className="camera-feature-panel" aria-label="物体照片识别">
          <div className="camera-panel-heading">
            <strong>物体照片识别</strong>
            <span>目标：消防栓/灭火器、无人机</span>
          </div>
          <label className={`camera-file-button object-upload ${isObjectBusy ? "disabled" : ""}`}>
            <input type="file" accept="image/*" capture="environment" onChange={analyzeUploadedObject} disabled={isObjectBusy} />
            上传照片识别
          </label>
          {objectResult && <p className="camera-result-text">{objectResult}</p>}
        </section>

        <div className="camera-source-note">
          <strong>Arduino 摄像头预留</strong>
          <p>
            后续硬件组把摄像头照片通过 <code>/api/hardware/image</code> 上传，字段为 device_id、camera_id、image。
          </p>
        </div>
      </article>
    </div>
  );
}

function captureVideoFrame(video: HTMLVideoElement | null): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const canvas = document.createElement("canvas");
    canvas.width = video?.videoWidth || 640;
    canvas.height = video?.videoHeight || 360;
    const canDrawVideo = Boolean(video && video.videoWidth > 0 && video.videoHeight > 0);
    const context = canDrawVideo ? canvas.getContext("2d") : null;
    if (context && video) {
      if (video.dataset.unmirror === "true") {
        context.translate(canvas.width, 0);
        context.scale(-1, 1);
      }
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
    }
    canvas.toBlob(
      (blob) => {
        if (blob) {
          resolve(blob);
        } else {
          reject(new Error("camera frame capture failed"));
        }
      },
      "image/jpeg",
      0.9
    );
  });
}

function clampBrightness(value: number) {
  return Math.min(100, Math.max(0, Math.round(value / 5) * 5));
}

function brightnessFromPointer(rect: DOMRect, clientX: number, clientY: number) {
  const centerX = rect.left + rect.width / 2;
  const centerY = rect.top + rect.height / 2;
  const degrees = Math.atan2(clientY - centerY, clientX - centerX) * (180 / Math.PI);
  const normalizedDegrees = (degrees + 90 + 360) % 360;
  return clampBrightness((normalizedDegrees / 360) * 100);
}

function DeviceScreen({
  devices,
  light,
  commandMessage,
  selectedRoomId,
  onAddDevice,
  onBrightnessChange,
  onDeleteDevice,
  onDeviceToggle,
  onLightToggle,
  onRoomChange
}: {
  devices: Record<string, Device>;
  light: Device;
  commandMessage: string;
  selectedRoomId: RoomId;
  onAddDevice: (roomName: string, type: string, name: string) => Promise<void>;
  onBrightnessChange: (value: number) => void;
  onDeleteDevice: (deviceId: string) => Promise<void>;
  onDeviceToggle: (deviceId: string) => void;
  onLightToggle: () => void;
  onRoomChange: (roomId: RoomId) => void;
}) {
  const isOn = light.status === "on";
  const brightness = light.brightness ?? 0;
  const [schedules, setSchedules] = useState<LightSchedule[]>(() => defaultLightSchedules.map((schedule) => ({ ...schedule })));
  const [showScheduleEditor, setShowScheduleEditor] = useState(false);
  const [draftSchedule, setDraftSchedule] = useState({ start: "22:30", end: "23:00", brightness: 20 });
  const [detailDeviceId, setDetailDeviceId] = useState<string | null>(null);
  const [addPanelOpen, setAddPanelOpen] = useState(false);
  const detailDevice = detailDeviceId ? devices[detailDeviceId] : null;
  const selectedRoom = homeRoomCards.find((room) => room.id === selectedRoomId) ?? homeRoomCards[0];
  const roomDevices = useMemo(() => {
    return Object.values(devices)
      .filter((device) => device.room === selectedRoom.name)
      .sort((first, second) => {
        const firstIndex = deviceOrder.indexOf(first.type);
        const secondIndex = deviceOrder.indexOf(second.type);
        return (firstIndex === -1 ? 99 : firstIndex) - (secondIndex === -1 ? 99 : secondIndex);
      });
  }, [devices, selectedRoom.name]);

  useEffect(() => {
    if (detailDeviceId && !devices[detailDeviceId]) {
      setDetailDeviceId(null);
    }
  }, [detailDeviceId, devices]);

  function updateBrightnessFromPointer(event: PointerEvent<HTMLDivElement>) {
    event.currentTarget.setPointerCapture?.(event.pointerId);
    onBrightnessChange(brightnessFromPointer(event.currentTarget.getBoundingClientRect(), event.clientX, event.clientY));
  }

  function saveSchedule() {
    const nextSchedule = {
      id: `custom-${Date.now()}`,
      start: draftSchedule.start,
      end: draftSchedule.end,
      brightness: draftSchedule.brightness,
      enabled: true
    };
    setSchedules((current) => [...current, nextSchedule]);
    setShowScheduleEditor(false);
    setDraftSchedule({ start: "22:30", end: "23:00", brightness: 20 });
  }

  function toggleSchedule(id: string) {
    setSchedules((current) => current.map((schedule) => (schedule.id === id ? { ...schedule, enabled: !schedule.enabled } : schedule)));
  }

  function deleteSchedule(id: string) {
    setSchedules((current) => current.filter((schedule) => schedule.id !== id));
  }

  function openDeviceDetail(deviceId: string) {
    const device = devices[deviceId];
    if (device) {
      setDetailDeviceId(deviceId);
    }
  }

  if (detailDevice && detailDevice.type !== "light") {
    const detailActive = isDeviceActive(detailDevice);
    const DetailIcon = deviceIconByType[detailDevice.type] ?? Settings;
    return (
      <section className="page-stack device-page device-detail-page">
        <div className={`dark-device-panel device-hero-panel type-${detailDevice.type}`}>
          <div className="device-topline">
            <button className="back-button" aria-label="返回设备列表" onClick={() => setDetailDeviceId(null)}>
              <ChevronRight size={20} />
            </button>
            <span>设备控制</span>
            <Settings size={20} />
          </div>
          <div className="lamp-layout device-detail-layout">
            <div>
              <h1>{detailDevice.name}</h1>
              <p>
                <span className="live-dot" /> {detailDevice.status === "offline" ? "离线" : "在线"}
              </p>
              <button className={`switch ${detailActive ? "is-on" : ""}`} aria-label={detailActive ? `关闭${detailDevice.name}` : `开启${detailDevice.name}`} onClick={() => onDeviceToggle(detailDevice.id)}>
                <span />
              </button>
              <small>{detailActive ? "已开启" : "已关闭"}</small>
            </div>
            <img className="device-detail-asset" src={deviceAssetByType[detailDevice.type] ?? deviceAssetByType.speaker} alt="" />
          </div>
        </div>

        <article className="control-card device-action-card">
          <div className="device-status-ring is-on">
            <DetailIcon size={36} />
            <strong>{detailActive ? "ON" : "OFF"}</strong>
            <span>{detailDevice.type === "camera" ? "实时画面" : detailDevice.type === "door" || detailDevice.type === "window" ? "门窗状态" : "远程控制"}</span>
          </div>
          <div className="device-action-metrics">
            <div>
              <span>房间</span>
              <strong>{detailDevice.room}</strong>
            </div>
            <div>
              <span>功率</span>
              <strong>{detailDevice.power_watts ?? 0} W</strong>
            </div>
            <div>
              <span>命令</span>
              <strong>{commandMessage || "待命"}</strong>
            </div>
          </div>
        </article>

        <article className="device-info-card">
          <SectionHeading title="运行信息" action="同步" actionLabel="同步设备状态" />
          <p>设备 ID：{detailDevice.id}</p>
          <p>房间：{detailDevice.room}</p>
          <p>状态：{detailActive ? "开启/触发" : "关闭/未触发"}</p>
          <p>命令状态：{commandMessage || "等待控制命令"}</p>
        </article>

        {commandMessage && <div className="toast">{commandMessage}</div>}
      </section>
    );
  }

  if (detailDevice?.type === "light") {
    return (
      <section className="page-stack device-page device-detail-page">
        <div className="dark-device-panel">
          <div className="device-topline">
            <button className="back-button" aria-label="返回设备列表" onClick={() => setDetailDeviceId(null)}>
              <ChevronRight size={20} />
            </button>
            <span>设备控制</span>
            <Settings size={20} />
          </div>
          <div className="lamp-layout">
            <div>
              <h1>客厅灯</h1>
              <p>
                <span className="live-dot" /> 在线
              </p>
              <button className={`switch ${isOn ? "is-on" : ""}`} aria-label={isOn ? "关闭客厅灯" : "开启客厅灯"} onClick={onLightToggle}>
                <span />
              </button>
              <small>{isOn ? "已开启" : "已关闭"}</small>
            </div>
            <div className="lamp-asset" aria-hidden="true" />
          </div>
        </div>

        <article className="control-card">
          <div
            className="brightness-ring"
            role="slider"
            tabIndex={0}
            aria-label="拖拽调整亮度"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={brightness}
            style={{ "--progress": `${brightness}%` } as CSSProperties}
            onPointerDown={updateBrightnessFromPointer}
            onPointerMove={(event) => {
              if (event.buttons === 1) updateBrightnessFromPointer(event);
            }}
            onKeyDown={(event) => {
              if (event.key === "ArrowUp" || event.key === "ArrowRight") onBrightnessChange(brightness + 5);
              if (event.key === "ArrowDown" || event.key === "ArrowLeft") onBrightnessChange(brightness - 5);
            }}
          >
            <div>
              <strong>{brightness}%</strong>
              <span>亮度</span>
            </div>
          </div>
          <div className="color-dots" aria-label="灯光颜色">
            {brightnessPresets.map((preset) => (
              <button
                key={preset.value}
                className={`color-dot ${brightness === preset.value ? "selected" : ""}`}
                style={{ "--dot-color": preset.color } as CSSProperties}
                aria-label={`设置亮度 ${preset.value}%`}
                aria-pressed={brightness === preset.value}
                onClick={() => onBrightnessChange(preset.value)}
              />
            ))}
          </div>
        </article>

        <article className="schedule-card">
          <SectionHeading title="定时设置" action="+" actionLabel="添加定时" onAction={() => setShowScheduleEditor(true)} />
          {showScheduleEditor && (
            <div className="schedule-editor">
              <div className="schedule-editor-header">
                <strong>新增定时</strong>
                <button className="save-schedule" onClick={saveSchedule}>
                  保存定时
                </button>
              </div>
              <label>
                开始时间
                <input
                  aria-label="开始时间"
                  type="time"
                  value={draftSchedule.start}
                  onChange={(event) => setDraftSchedule((current) => ({ ...current, start: event.target.value }))}
                />
              </label>
              <label>
                结束时间
                <input
                  aria-label="结束时间"
                  type="time"
                  value={draftSchedule.end}
                  onChange={(event) => setDraftSchedule((current) => ({ ...current, end: event.target.value }))}
                />
              </label>
              <div className="schedule-preset-row" aria-label="定时亮度">
                {brightnessPresets.map((preset) => (
                  <button
                    key={preset.value}
                    className={draftSchedule.brightness === preset.value ? "active" : ""}
                    aria-pressed={draftSchedule.brightness === preset.value}
                    onClick={() => setDraftSchedule((current) => ({ ...current, brightness: preset.value }))}
                  >
                    {preset.value}%
                  </button>
                ))}
              </div>
            </div>
          )}
          {schedules.map((schedule) => (
            <ScheduleRow key={schedule.id} schedule={schedule} onDelete={() => deleteSchedule(schedule.id)} onToggle={() => toggleSchedule(schedule.id)} />
          ))}
        </article>

        {commandMessage && <div className="toast">{commandMessage}</div>}
      </section>
    );
  }

  return (
    <section className="page-stack device-page">
      <header className="all-devices-header">
        <div>
          <h1>{selectedRoom.name}</h1>
          <p>{selectedRoom.title} devices ({roomDevices.length})</p>
        </div>
        <button aria-label={`添加${selectedRoom.name}设备`} onClick={() => setAddPanelOpen((open) => !open)}>
          <Settings size={18} />
        </button>
      </header>

      <div className="room-tabs" aria-label="房间设备筛选">
        {homeRoomCards.map((room) => (
          <button key={room.id} className={room.id === selectedRoomId ? "active" : ""} onClick={() => onRoomChange(room.id)}>
            {room.name}
          </button>
        ))}
      </div>

      {addPanelOpen && <AddDevicePanel roomName={selectedRoom.name} onAdd={onAddDevice} onClose={() => setAddPanelOpen(false)} />}

      <div className="all-devices-grid">
        {roomDevices.map((device) => (
          <AllDeviceCard key={device.id} device={device} onDelete={onDeleteDevice} onOpen={openDeviceDetail} onToggle={onDeviceToggle} />
        ))}
      </div>

      {commandMessage && <div className="toast">{commandMessage}</div>}
    </section>
  );
}

function AllDeviceCard({
  device,
  onDelete,
  onOpen,
  onToggle
}: {
  device: Device;
  onDelete: (deviceId: string) => Promise<void>;
  onOpen: (deviceId: string) => void;
  onToggle: (deviceId: string) => void;
}) {
  const active = isDeviceActive(device);
  return (
    <article className={`all-device-card type-${device.type} ${active ? "active" : ""}`} aria-label={`${device.name}总览卡片`}>
      <button className="all-device-main" aria-label={`${device.name}详情`} onClick={() => onOpen(device.id)}>
        <span className="all-device-image">
          <img src={deviceAssetByType[device.type] ?? deviceAssetByType.speaker} alt="" />
        </span>
        <span className="all-device-copy">
          <strong>{device.name}</strong>
          <small>{device.room}</small>
        </span>
      </button>
      <button className={`all-device-switch ${active ? "is-on" : ""}`} aria-label={active ? `关闭${device.name}` : `开启${device.name}`} onClick={() => onToggle(device.id)}>
        <span className="all-device-switch-knob" />
        <span className="all-device-switch-text">{active ? "On" : "Off"}</span>
      </button>
      <button className="all-device-delete" aria-label={`删除${device.name}`} onClick={() => onDelete(device.id)}>
        删除
      </button>
    </article>
  );
}

function AddDevicePanel({
  roomName,
  onAdd,
  onClose
}: {
  roomName: string;
  onAdd: (roomName: string, type: string, name: string) => Promise<void>;
  onClose: () => void;
}) {
  const [type, setType] = useState(deviceTypeOptions[0].type);
  const selectedType = deviceTypeOptions.find((item) => item.type === type) ?? deviceTypeOptions[0];
  const [name, setName] = useState(selectedType.defaultName);
  const [busy, setBusy] = useState(false);

  function changeType(nextType: string) {
    const next = deviceTypeOptions.find((item) => item.type === nextType) ?? deviceTypeOptions[0];
    setType(next.type);
    setName(next.defaultName);
  }

  async function submit() {
    setBusy(true);
    await onAdd(roomName, type, name);
    setBusy(false);
    onClose();
  }

  return (
    <article className="add-device-panel">
      <div className="add-device-heading">
        <strong>添加{roomName}设备</strong>
        <button aria-label="关闭添加设备" onClick={onClose}>
          <X size={16} />
        </button>
      </div>
      <label>
        设备类型
        <select aria-label="设备类型" value={type} onChange={(event) => changeType(event.target.value)}>
          {deviceTypeOptions.map((option) => (
            <option key={option.type} value={option.type}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <label>
        设备名称
        <input aria-label="设备名称" value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <button className="modal-primary-button" onClick={submit} disabled={busy}>
        添加设备
      </button>
    </article>
  );
}

function SecurityScreen({
  detail,
  events,
  faceMessage,
  onCloseDetail,
  onFaceDecision,
  onOpenDetail
}: {
  detail: SecurityDetail;
  events: EventItem[];
  faceMessage: string;
  onCloseDetail: () => void;
  onFaceDecision: (decision: FaceDecision) => void;
  onOpenDetail: (detail: SecurityDetail) => void;
}) {
  const [faceDecision, setFaceDecision] = useState<FaceDecision>("pending");
  const faceCopy = faceDecisionCopy[faceDecision];

  function chooseFaceDecision(decision: FaceDecision) {
    setFaceDecision(decision);
    onFaceDecision(decision);
  }

  return (
    <section className="page-stack security-layout">
      <article className="security-camera-gate">
        <div className="security-live-wrap">
          <button className="security-live-button" aria-label="查看门口摄像头实时画面" onClick={() => onOpenDetail("face-upload")}>
          <img src="/assets/living-room-camera.png" alt="门口摄像头实时画面" />
          <span>
            <Camera size={18} />
            摄像头画面 · 点击查看实时画面
          </span>
          </button>
          <button className="security-upload-hotspot" aria-label="上传访客照片" onClick={() => onOpenDetail("face-upload")}>
            <Camera size={18} />
          </button>
        </div>
        <button className="security-capture-button" onClick={() => onOpenDetail("face-upload")}>
          拍照识别
        </button>
        <div className={`security-visitor-state ${faceCopy.tone}`}>
          <div>
            <strong>{faceCopy.title}</strong>
            <p>{faceCopy.detail}</p>
          </div>
          <span>09:21</span>
        </div>
        <div className="security-camera-actions">
          <button onClick={() => chooseFaceDecision("approved")}>通过</button>
          <button onClick={() => chooseFaceDecision("rejected")}>拒绝</button>
          <button onClick={() => chooseFaceDecision("calling")}>询问</button>
        </div>
        {faceMessage && <div className="inline-result">{faceMessage}</div>}
      </article>

      <article className="security-management-card">
        <button onClick={() => onOpenDetail("resident")}>添加住户</button>
        <button onClick={() => onOpenDetail("members")}>信息管理</button>
      </article>

      <article className="security-object-card">
        <button onClick={() => onOpenDetail("fire_hydrant")}>
          <ShieldCheck size={24} />
          <span>消防栓识别</span>
        </button>
        <button onClick={() => onOpenDetail("drone")}>
          <Camera size={24} />
          <span>无人机识别</span>
        </button>
      </article>

      {detail && <SecurityModal detail={detail} events={events} onClose={onCloseDetail} />}
    </section>
  );
}

function SecurityModal({ detail, events, onClose }: { detail: SecurityDetail; events: EventItem[]; onClose: () => void }) {
  if (!detail) return null;

  if (detail === "events") {
    return (
      <ModalShell title="全部事件记录" closeLabel="关闭全部事件记录" onClose={onClose}>
        <div className="modal-list">
          {events.map((event) => (
            <p key={event.id}>
              {event.timestamp.slice(11, 16)} · {event.title} · {event.detail}
            </p>
          ))}
        </div>
      </ModalShell>
    );
  }

  if (detail === "face-upload") {
    return <FaceCaptureIdentifyModal onClose={onClose} />;
  }

  if (detail === "resident") {
    return <ResidentFivePhotoEnrollModal onClose={onClose} />;
  }

  if (detail === "members") {
    return <MemberManagementModal onClose={onClose} />;
  }

  if (detail === "drone" || detail === "fire_hydrant") {
    return <ObjectRecognitionModal target={detail} onClose={onClose} />;
  }

  return null;
}

function ModalShell({
  title,
  closeLabel,
  onClose,
  children
}: {
  title: string;
  closeLabel: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="security-modal-backdrop">
      <article className="security-modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="security-modal-title">
          <strong>{title}</strong>
          <button aria-label={closeLabel} onClick={onClose}>
            <X size={16} />
          </button>
        </div>
        {children}
      </article>
    </div>
  );
}

function useFilePreview(file: File | null) {
  const [preview, setPreview] = useState("");

  useEffect(() => {
    if (!file || typeof URL === "undefined" || !URL.createObjectURL) {
      setPreview("");
      return undefined;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return preview;
}

function useFilePreviews(files: File[]) {
  const [previews, setPreviews] = useState<string[]>([]);

  useEffect(() => {
    if (!files.length || typeof URL === "undefined" || !URL.createObjectURL) {
      setPreviews([]);
      return undefined;
    }
    const urls = files.map((file) => URL.createObjectURL(file));
    setPreviews(urls);
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, [files]);

  return previews;
}

function formatFaceIdentifyMessage(result: {
  authorized?: boolean;
  member?: { name?: string } | null;
  match?: { face_token?: string; reason?: string; confidence?: number; candidate?: string } | null;
}) {
  const matchedName = result.member?.name ?? result.match?.face_token ?? "未授权人员";
  if (result.authorized) {
    return `识别通过：${matchedName}`;
  }

  const reasonCopy: Record<string, string> = {
    no_face_detected: "未检测到清晰人脸，请重新拍摄正脸照片",
    below_threshold: "相似度不足，已拒绝入户",
    ambiguous_match: "候选人过于相似，需要人工确认",
    no_registered_faces: "白名单暂无可用人脸样本",
    unknown: "未授权人员"
  };
  const reason = result.match?.reason ?? "unknown";
  return `识别拒绝：${reasonCopy[reason] ?? matchedName}`;
}

type FaceIdentifyResult = {
  authorized?: boolean;
  member?: { name?: string } | null;
  match?: { face_token?: string; reason?: string; confidence?: number; candidate?: string } | null;
};

type FaceScanProgress = {
  attempts: number;
  streak: number;
  memberName: string;
  confidence: number;
  accepted: boolean;
};

function waitForFrameInterval(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function isCameraSecureContext() {
  return window.isSecureContext || window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
}

function getFaceScanCandidate(result: FaceIdentifyResult) {
  const faceToken = result.match?.face_token ?? "";
  const memberName = result.member?.name ?? faceToken;
  const confidence = Number(result.match?.confidence ?? (result.authorized ? 1 : 0));
  const key = faceToken || memberName;
  const accepted = Boolean(result.authorized && key && key !== "stranger" && confidence >= faceScanMinConfidence);
  return { key, memberName, confidence, accepted };
}

async function scanLiveFaceFrames({
  video,
  cameraId,
  shouldContinue,
  onProgress
}: {
  video: HTMLVideoElement | null;
  cameraId: string;
  shouldContinue?: () => boolean;
  onProgress?: (progress: FaceScanProgress) => void;
}) {
  let streak = 0;
  let streakKey = "";
  let streakMemberName = "";

  for (let attempts = 1; attempts <= faceScanMaxAttempts; attempts += 1) {
    if (shouldContinue && !shouldContinue()) {
      throw new Error("face scan cancelled");
    }

    const frame = await captureVideoFrame(video);
    const result = (await identifyFaceImage({ image: frame, cameraId })) as FaceIdentifyResult;
    const candidate = getFaceScanCandidate(result);

    if (candidate.accepted) {
      if (candidate.key === streakKey) {
        streak += 1;
      } else {
        streakKey = candidate.key;
        streak = 1;
      }
      streakMemberName = candidate.memberName;
    } else {
      streak = 0;
      streakKey = "";
      streakMemberName = "";
    }

    onProgress?.({
      attempts,
      streak,
      memberName: candidate.memberName || streakMemberName || "未授权人员",
      confidence: candidate.confidence,
      accepted: candidate.accepted
    });

    if (streak >= faceScanRequiredStreak) {
      return `识别通过：${streakMemberName}（连续 ${faceScanRequiredStreak} 帧高置信度）`;
    }

    if (attempts < faceScanMaxAttempts) {
      await waitForFrameInterval(faceScanIntervalMs);
    }
  }

  throw new Error("face scan did not reach the confidence streak");
}

function FaceCaptureIdentifyModal({ onClose }: { onClose: () => void }) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const scanActiveRef = useRef(false);
  const [cameraReady, setCameraReady] = useState(false);
  const [cameraStatus, setCameraStatus] = useState("正在连接手机摄像头...");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState({ attempts: 0, streak: 0 });

  useEffect(() => {
    let cancelled = false;

    async function startCamera() {
      if (!isCameraSecureContext()) {
        setCameraStatus("手机浏览器需要 HTTPS 才能调用摄像头，请使用 HTTPS 局域网地址或本机 localhost。");
        return;
      }

      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraStatus("当前浏览器不支持摄像头调用，请更换 Chrome/Edge/Safari 后重试。");
        return;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
        setCameraReady(true);
        setCameraStatus("摄像头已连接，请让访客正对镜头后开始识别。");
      } catch {
        setCameraStatus("摄像头打开失败：请检查浏览器权限，或使用 HTTPS/localhost 地址访问。");
      }
    }

    startCamera();

    return () => {
      cancelled = true;
      scanActiveRef.current = false;
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  async function startScan() {
    setBusy(true);
    scanActiveRef.current = true;
    setProgress({ attempts: 0, streak: 0 });
    setMessage(`正在实时识别：0/${faceScanRequiredStreak}`);
    try {
      const result = await scanLiveFaceFrames({
        video: videoRef.current,
        cameraId: "door-camera-live",
        shouldContinue: () => scanActiveRef.current,
        onProgress: ({ attempts, streak, memberName, confidence }) => {
          setProgress({ attempts, streak });
          setMessage(`实时识别中：${memberName} ${streak}/${faceScanRequiredStreak}，置信度 ${Math.round(confidence * 100)}%`);
        }
      });
      setMessage(result);
    } catch {
      if (scanActiveRef.current) {
        setMessage(`识别未通过：没有达到连续 ${faceScanRequiredStreak} 帧高置信度，请调整光线、距离和正脸角度后重试。`);
      }
    } finally {
      scanActiveRef.current = false;
      setBusy(false);
    }
  }

  function stopScan() {
    scanActiveRef.current = false;
    setBusy(false);
    setMessage("已停止实时识别。");
  }

  return (
    <ModalShell title="实时人脸识别" closeLabel="关闭实时人脸识别" onClose={onClose}>
      <div className="modal-live-camera">
        <video ref={videoRef} aria-label="门口摄像头实时人脸识别画面" data-unmirror="true" autoPlay muted playsInline />
        <span>{cameraStatus}</span>
      </div>
      <div className="face-scan-meter" aria-label="连续高置信识别进度">
        <strong>
          {progress.streak}/{faceScanRequiredStreak}
        </strong>
        <span>连续高置信帧</span>
        <small>已检测 {progress.attempts}/{faceScanMaxAttempts} 帧</small>
      </div>
      <button className="modal-primary-button" onClick={startScan} disabled={busy || !cameraReady}>
        开始实时识别
      </button>
      {busy && (
        <button className="modal-secondary-button" onClick={stopScan}>
          停止识别
        </button>
      )}
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function ResidentFivePhotoEnrollModal({ onClose }: { onClose: () => void }) {
  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const albumInputRef = useRef<HTMLInputElement | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [name, setName] = useState("王同学");
  const [gender, setGender] = useState("女");
  const [phone, setPhone] = useState("13800138000");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const previews = useFilePreviews(files);

  function addCameraPhoto(event: ChangeEvent<HTMLInputElement>) {
    const nextFile = event.currentTarget.files?.[0] ?? null;
    event.currentTarget.value = "";
    if (!nextFile) {
      return;
    }
    setFiles((current) => {
      if (current.length >= faceEnrollmentPhotoCount) {
        setMessage(`已经收集 ${faceEnrollmentPhotoCount} 张照片，如需重拍请先删除一张。`);
        return current;
      }
      const nextFiles = [...current, nextFile];
      setMessage(`已添加第 ${nextFiles.length}/${faceEnrollmentPhotoCount} 张住户照片`);
      return nextFiles;
    });
  }

  function chooseAlbumPhotos(event: ChangeEvent<HTMLInputElement>) {
    const nextFiles = Array.from(event.currentTarget.files ?? []);
    event.currentTarget.value = "";
    if (nextFiles.length !== faceEnrollmentPhotoCount) {
      setFiles([]);
      setMessage(`相册必须一次选择正好 ${faceEnrollmentPhotoCount} 张，当前 ${nextFiles.length} 张`);
      return;
    }
    setFiles(nextFiles);
    setMessage("");
  }

  function removePhoto(index: number) {
    setFiles((current) => current.filter((_, currentIndex) => currentIndex !== index));
    setMessage("");
  }

  async function submit() {
    if (files.length !== faceEnrollmentPhotoCount) {
      setMessage(`请上传正好 ${faceEnrollmentPhotoCount} 张住户照片，当前 ${files.length}/${faceEnrollmentPhotoCount}`);
      return;
    }
    setBusy(true);
    setMessage("正在保存住户信息并建立人脸白名单...");
    try {
      const faceToken = name.trim() ? `${name.trim()}-${Date.now()}` : `resident-${Date.now()}`;
      const result = await enrollFaceSample({
        images: files,
        name,
        gender,
        phone,
        faceToken,
        cameraId: "resident-enroll"
      });
      setMessage(`已添加住户：${result.member?.name ?? name}`);
    } catch {
      setMessage(`添加失败：请检查是否已上传 ${faceEnrollmentPhotoCount} 张照片或后端服务`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalShell title="添加住户" closeLabel="关闭添加住户" onClose={onClose}>
      <input
        ref={cameraInputRef}
        className="hidden-file-input"
        type="file"
        accept="image/*"
        capture="user"
        aria-label="拍照添加住户照片"
        onChange={addCameraPhoto}
      />
      <input
        ref={albumInputRef}
        className="hidden-file-input"
        type="file"
        accept="image/*"
        multiple
        aria-label="从相册选择五张住户照片"
        onChange={chooseAlbumPhotos}
      />
      <div className="resident-upload-actions">
        <button className="modal-secondary-button" onClick={() => cameraInputRef.current?.click()} disabled={busy || files.length >= faceEnrollmentPhotoCount}>
          拍照添加一张
        </button>
        <button className="modal-secondary-button" onClick={() => albumInputRef.current?.click()} disabled={busy}>
          从相册选择 5 张
        </button>
      </div>
      <div className="modal-file-button resident-photo-drop">
        {previews.length ? (
          <div className="resident-preview-grid">
            {previews.map((src, index) => (
              <button key={src} type="button" className="resident-preview-button" aria-label={`删除住户照片${index + 1}`} onClick={() => removePhoto(index)}>
                <img className="upload-preview-thumb" src={src} alt={`住户照片${index + 1}`} />
              </button>
            ))}
          </div>
        ) : (
          <span>请通过拍照逐张添加，或从相册一次选择 5 张住户照片</span>
        )}
      </div>
      <p className="photo-count-note">已选择 {files.length}/{faceEnrollmentPhotoCount} 张</p>
      <label className="modal-field">
        <span>住户姓名</span>
        <input aria-label="住户姓名" value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <label className="modal-field">
        <span>性别</span>
        <select aria-label="性别" value={gender} onChange={(event) => setGender(event.target.value)}>
          <option value="女">女</option>
          <option value="男">男</option>
          <option value="其他">其他</option>
        </select>
      </label>
      <label className="modal-field">
        <span>手机号</span>
        <input aria-label="手机号" value={phone} onChange={(event) => setPhone(event.target.value)} />
      </label>
      <button className="modal-primary-button" onClick={submit} disabled={busy}>
        保存住户
      </button>
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function FaceIdentifyModal({ onClose }: { onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const preview = useFilePreview(file);

  async function submit() {
    if (!file) {
      setMessage("请先选择访客照片");
      return;
    }
    setBusy(true);
    setMessage("正在调用人脸识别接口...");
    try {
      const result = await identifyFaceImage({ image: file, cameraId: "door-camera" });
      setMessage(formatFaceIdentifyMessage(result));
    } catch {
      setMessage("识别失败：请检查后端服务");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalShell title="人脸照片识别" closeLabel="关闭人脸照片识别" onClose={onClose}>
      <label className="modal-file-button">
        <input type="file" accept="image/*" capture="environment" aria-label="选择访客照片" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        {preview ? <img className="upload-preview-image" src={preview} alt="访客照片预览" /> : <span>{file ? file.name : "设备端拍照或选择访客照片"}</span>}
      </label>
      <button className="modal-primary-button" onClick={submit} disabled={busy}>
        识别人脸
      </button>
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function ResidentEnrollModal({ onClose }: { onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("王同学");
  const [gender, setGender] = useState("女");
  const [phone, setPhone] = useState("13800138000");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const preview = useFilePreview(file);

  async function submit() {
    if (!file) {
      setMessage("请先选择住户照片");
      return;
    }
    setBusy(true);
    setMessage("正在保存住户信息...");
    try {
      const faceToken = name.trim() ? `${name.trim()}-${Date.now()}` : `resident-${Date.now()}`;
      const result = await enrollFaceSample({
        images: [file],
        name,
        gender,
        phone,
        faceToken,
        cameraId: "resident-enroll"
      });
      setMessage(`已添加住户：${result.member?.name ?? name}`);
    } catch {
      setMessage("添加失败：请检查后端服务");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalShell title="添加住户" closeLabel="关闭添加住户" onClose={onClose}>
      <label className="modal-file-button">
        <input type="file" accept="image/*" capture="environment" aria-label="选择住户照片" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        {preview ? <img className="upload-preview-image" src={preview} alt="住户照片预览" /> : <span>{file ? file.name : "设备端拍照或选择住户照片"}</span>}
      </label>
      <label className="modal-field">
        <span>住户姓名</span>
        <input aria-label="住户姓名" value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <label className="modal-field">
        <span>性别</span>
        <select aria-label="性别" value={gender} onChange={(event) => setGender(event.target.value)}>
          <option value="女">女</option>
          <option value="男">男</option>
          <option value="其他">其他</option>
        </select>
      </label>
      <label className="modal-field">
        <span>手机号</span>
        <input aria-label="手机号" value={phone} onChange={(event) => setPhone(event.target.value)} />
      </label>
      <button className="modal-primary-button" onClick={submit} disabled={busy}>
        保存住户
      </button>
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function MemberManagementModal({ onClose }: { onClose: () => void }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [message, setMessage] = useState("正在读取住户信息...");
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getMembers()
      .then((items) => {
        if (!cancelled) {
          setMembers(items);
          setMessage(items.length ? "" : "暂无住户信息");
        }
      })
      .catch(() => {
        if (!cancelled) setMessage("住户信息读取失败");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function removeMember(member: Member) {
    setBusyId(member.id);
    try {
      await deleteMember(member.id);
      setMembers((current) => current.filter((item) => item.id !== member.id));
      setMessage(`已删除住户：${member.name}`);
    } catch {
      setMessage("删除失败：请检查后端服务");
    } finally {
      setBusyId(null);
      setConfirmingId(null);
    }
  }

  return (
    <ModalShell title="住户信息管理" closeLabel="关闭住户信息管理" onClose={onClose}>
      <div className="member-list">
        {members.map((member) => (
          <article className="member-row" key={member.id}>
            {member.photo_url ? <img src={assetUrl(member.photo_url)} alt={`${member.name}照片`} /> : <span>{member.avatar}</span>}
            <div>
              <strong>{member.name}</strong>
              <p>{member.gender || "未填"} · {member.phone || "未填手机号"}</p>
              <small>{member.role} · {member.authorized ? "允许进入" : "未授权"}</small>
            </div>
            <div className="member-actions">
              {confirmingId === member.id ? (
                <button className="confirm-delete-button" aria-label={`确认删除${member.name}`} disabled={busyId === member.id} onClick={() => removeMember(member)}>
                  确认删除
                </button>
              ) : (
                <button className="danger-text-button" aria-label={`删除${member.name}`} onClick={() => setConfirmingId(member.id)}>
                  删除
                </button>
              )}
            </div>
          </article>
        ))}
      </div>
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function ObjectRecognitionModal({ target, onClose }: { target: "drone" | "fire_hydrant"; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const preview = useFilePreview(file);
  const copy = target === "drone"
    ? { title: "无人机识别", input: "选择无人机照片", button: "开始识别无人机", cameraId: "drone-upload-camera", label: "drone" }
    : { title: "消防栓识别", input: "选择消防栓照片", button: "开始识别消防栓", cameraId: "fire-hydrant-upload-camera", label: "fire_hydrant" };

  async function submit() {
    if (!file) {
      setMessage(`请先${copy.input}`);
      return;
    }
    setBusy(true);
    setMessage("正在调用目标识别接口...");
    try {
      const result = await analyzeCameraImage(file, copy.cameraId, copy.label);
      const match = (result.recognitions ?? []).find((item: { label: string }) => item.label === copy.label || (copy.label === "fire_hydrant" && item.label === "fire_extinguisher"));
      if (match) {
        const label = copy.label === "fire_hydrant" && match.label === "fire_extinguisher" ? "消防栓/灭火器" : recognitionLabelNames[match.label] ?? match.label;
        setMessage(`识别结果：${label} ${Math.round(Number(match.confidence ?? 0) * 100)}%`);
      } else {
        setMessage("识别结果：未发现目标");
      }
    } catch {
      setMessage("识别失败：请检查后端服务或模型运行状态");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalShell title={copy.title} closeLabel={`关闭${copy.title}`} onClose={onClose}>
      <label className="modal-file-button">
        <input type="file" accept="image/*" capture="environment" aria-label={copy.input} onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        {preview ? <img className="upload-preview-image" src={preview} alt={`${copy.title}照片预览`} /> : <span>{file ? file.name : "设备端拍照或选择照片"}</span>}
      </label>
      <button className="modal-primary-button" onClick={submit} disabled={busy}>
        {copy.button}
      </button>
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function assetUrl(path: string) {
  if (!path || path.startsWith("http")) return path;
  return path;
}

function loadStoredUser(): UserProfile | null {
  if (typeof window === "undefined") return null;
  try {
    const stored = window.localStorage.getItem(userStorageKey);
    return stored ? (JSON.parse(stored) as UserProfile) : null;
  } catch {
    return null;
  }
}

function PersonDetailPanel({ onClose }: { onClose: () => void }) {
  const [whitelist, setWhitelist] = useState<string[]>(["张同学", "李同学"]);
  const hasVisitor = whitelist.includes("临时访客");

  return (
    <article className="detail-panel">
      <div className="detail-title">
        <strong>人物识别详情</strong>
        <button aria-label="关闭人物识别详情" onClick={onClose}>
          <X size={16} />
        </button>
      </div>
      <p>门口摄像头 · 置信度 91%</p>
      <p>识别到 1 名访客等待门禁确认。</p>
      <div className="whitelist-box">
        <strong>人脸识别白名单</strong>
        {whitelist.map((name) => (
          <span key={name}>{name} · 允许进入</span>
        ))}
      </div>
      <button className="detail-action-button" onClick={() => setWhitelist((current) => (hasVisitor ? current : [...current, "临时访客"]))}>
        添加到白名单
      </button>
      {hasVisitor && <p className="success-note">访客已加入白名单</p>}
    </article>
  );
}

function StatsScreen({
  stats,
  activeRange,
  selectedDate,
  onDateChange,
  onRangeChange
}: {
  stats: StatsSummary;
  activeRange: StatsRange;
  selectedDate: string;
  onDateChange: (date: string) => void;
  onRangeChange: (range: StatsRange, date?: string) => void;
}) {
  const [dateMenuOpen, setDateMenuOpen] = useState(false);
  const maxEnergy = useMemo(() => Math.max(...stats.energy_points.map((point) => point.value), 1), [stats.energy_points]);
  const energyChartMax = useMemo(() => {
    const baseMax = activeRange === "day" ? 4 : activeRange === "week" ? 8 : 50;
    return Math.max(baseMax, Math.ceil(maxEnergy * 1.2));
  }, [activeRange, maxEnergy]);
  const energyChartTicks = useMemo(() => {
    const divisions = activeRange === "month" ? 5 : 4;
    return Array.from({ length: divisions + 1 }, (_, index) => energyChartMax - (energyChartMax / divisions) * index);
  }, [activeRange, energyChartMax]);
  const rangeLabel = activeRange === "day" ? "今日" : activeRange === "week" ? "本周" : "本月";
  const energyGoal = activeRange === "day" ? 18 : activeRange === "week" ? 120 : 100;
  const energyProgress = Math.max(8, Math.min(92, (stats.energy_today_kwh / energyGoal) * 100));
  const usageTips = stats.usage.slice(0, 2).map((item, index) => ({
    ...item,
    saving: index === 0 ? "节省 7.9 kWh" : "建议定时关闭"
  }));

  function selectRange(range: StatsRange) {
    onRangeChange(range, selectedDate);
  }

  const pickerType = activeRange === "day" ? "date" : activeRange === "week" ? "week" : "month";
  const pickerLabel = activeRange === "day" ? "选择统计日期" : activeRange === "week" ? "选择统计周" : "选择统计月份";
  const pickerValue = formatStatsPickerValue(selectedDate, activeRange);

  return (
    <section className="page-stack stats-page">
      <div className="plain-title">
        <h1>数据统计</h1>
        <button
          className="icon-button"
          aria-label="选择日期"
          aria-expanded={dateMenuOpen}
          onClick={() => setDateMenuOpen((open) => !open)}
        >
          <Clock size={18} />
        </button>
        {dateMenuOpen && (
          <div className="stats-date-menu" aria-label="时间范围选择">
            <button className={activeRange === "day" ? "active" : ""} onClick={() => selectRange("day")}>
              今日
            </button>
            <button className={activeRange === "week" ? "active" : ""} onClick={() => selectRange("week")}>
              本周
            </button>
            <button className={activeRange === "month" ? "active" : ""} onClick={() => selectRange("month")}>
              本月
            </button>
            <label className="stats-date-picker">
              {pickerLabel}
              <input aria-label={pickerLabel} type={pickerType} value={pickerValue} onChange={(event) => onDateChange(event.target.value)} />
            </label>
          </div>
        )}
      </div>

      <div className="segmented">
        <button className={activeRange === "day" ? "active" : ""} aria-pressed={activeRange === "day"} onClick={() => selectRange("day")}>
          日
        </button>
        <button className={activeRange === "week" ? "active" : ""} aria-pressed={activeRange === "week"} onClick={() => selectRange("week")}>
          周
        </button>
        <button className={activeRange === "month" ? "active" : ""} aria-pressed={activeRange === "month"} onClick={() => selectRange("month")}>
          月
        </button>
      </div>

      <article className="stats-card stats-energy-overview">
        <div className="energy-dashboard-ring" style={{ "--energy-progress": `${energyProgress}%` } as CSSProperties}>
          <div className="energy-core">
            <strong>{stats.energy_today_kwh} kWh</strong>
            <span>{rangeLabel}用电量</span>
          </div>
        </div>
        <div className="energy-scale-row">
          <span>0 kWh</span>
          <span>{energyGoal} kWh 目标</span>
        </div>
      </article>

      <article className="stats-card usage-tips-card">
        <SectionHeading title="Usage tips" action={rangeLabel} />
        <div className="usage-tip-list">
          {usageTips.map((item, index) => {
            const Icon = index === 0 ? AirVent : Lightbulb;
            return (
              <div className="usage-tip-row" key={item.name}>
                <span className="usage-tip-icon">
                  <Icon size={18} />
                </span>
                <div>
                  <strong>{item.name}</strong>
                  <p>{item.hours} h 运行时长</p>
                </div>
                <small>{item.saving}</small>
              </div>
            );
          })}
        </div>
      </article>

      <article className="stats-card energy-consumption-card">
        <SectionHeading title="Energy consumption" action={rangeLabel} />
        <div className="energy-chart" aria-label={`${rangeLabel}能耗柱状图`}>
          <div className="energy-y-axis" aria-hidden="true">
            {energyChartTicks.map((tick) => (
              <span key={tick}>{formatEnergyTick(tick)}</span>
            ))}
          </div>
          <div className="energy-plot">
            <div className="energy-grid-lines" aria-hidden="true">
              {energyChartTicks.map((tick) => (
                <span key={tick} />
              ))}
            </div>
            <div className="energy-bars">
          {stats.energy_points.map((point, index) => (
                <div className="energy-bar-column" key={point.label}>
                  <div className="energy-bar-track">
                    <span
                      className="energy-bar-fill"
                      style={{ height: `${Math.max(18, Math.min(96, (point.value / energyChartMax) * 100))}%` }}
                aria-label={`${point.label} ${point.value} kWh`}
              />
                  </div>
              <small>{point.label}</small>
            </div>
          ))}
            </div>
          </div>
        </div>
      </article>
    </section>
  );
}

function formatEnergyTick(value: number) {
  const rounded = Math.abs(value - Math.round(value)) < 0.01 ? Math.round(value) : Number(value.toFixed(1));
  return `${rounded}kWh`;
}

function formatStatsPickerValue(value: string, range: StatsRange) {
  if (range === "week") {
    if (/^\d{4}-W\d{2}$/.test(value)) return value;
    return dateToWeekValue(value);
  }
  if (range === "month") {
    if (/^\d{4}-\d{2}$/.test(value)) return value;
    return value.slice(0, 7);
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  return new Date().toISOString().slice(0, 10);
}

function makeInitialStatsDates(): Record<StatsRange, string> {
  const today = new Date().toISOString().slice(0, 10);
  return {
    day: today,
    week: dateToWeekValue(today),
    month: today.slice(0, 7)
  };
}

function dateToWeekValue(value: string) {
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T00:00:00`) : new Date();
  const target = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNumber = target.getUTCDay() || 7;
  target.setUTCDate(target.getUTCDate() + 4 - dayNumber);
  const yearStart = new Date(Date.UTC(target.getUTCFullYear(), 0, 1));
  const weekNumber = Math.ceil(((target.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
  return `${target.getUTCFullYear()}-W${String(weekNumber).padStart(2, "0")}`;
}

function AuthProfileModal({
  currentUser,
  onAuthenticated,
  onLogout,
  onClose
}: {
  currentUser: UserProfile | null;
  onAuthenticated: (user: UserProfile) => void;
  onLogout: () => void;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"login" | "register" | "profile">(currentUser ? "profile" : "login");
  const [username, setUsername] = useState(currentUser?.username ?? "");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState(currentUser?.display_name ?? "");
  const [phone, setPhone] = useState(currentUser?.phone ?? "");
  const [avatar, setAvatar] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const preview = useFilePreview(avatar);

  useEffect(() => {
    if (!currentUser) {
      setMode((current) => (current === "profile" ? "login" : current));
      return;
    }
    setMode("profile");
    setUsername(currentUser.username);
    setDisplayName(currentUser.display_name);
    setPhone(currentUser.phone);
  }, [currentUser]);

  async function submit() {
    setBusy(true);
    setMessage("");
    try {
      if (mode === "login") {
        const user = await loginUser({ username, password });
        onAuthenticated(user);
        onClose();
      } else if (mode === "register") {
        const user = await registerUser({ username, password, display_name: displayName, phone });
        onAuthenticated(user);
        onClose();
      } else if (currentUser) {
        const user = await updateProfile({ userId: currentUser.id, displayName, phone, avatar });
        onAuthenticated(user);
        setMessage("资料已保存");
      }
    } catch {
      setMessage("操作失败：请检查后端服务或账号信息");
    } finally {
      setBusy(false);
    }
  }

  function switchToRegister() {
    setMode("register");
    setMessage("");
    setDisplayName("");
    setPhone("");
    setAvatar(null);
  }

  function logout() {
    onLogout();
    setUsername("");
    setPassword("");
    setDisplayName("");
    setPhone("");
    setAvatar(null);
    setMode("login");
    setMessage("已退出登录");
  }

  const title = mode === "profile" ? "个人信息" : mode === "register" ? "注册账号" : "登录";
  const closeLabel = `关闭${title}`;

  return (
    <ModalShell title={title} closeLabel={closeLabel} onClose={onClose}>
      {mode !== "profile" && (
        <>
          <label className="modal-field">
            <span>账号</span>
            <input aria-label="登录账号" value={username} onChange={(event) => setUsername(event.target.value)} />
          </label>
          <label className="modal-field">
            <span>密码</span>
            <input aria-label="登录密码" type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
        </>
      )}
      {mode !== "login" && (
        <>
          <label className="modal-file-button compact-upload">
            <input type="file" accept="image/*" aria-label="选择头像" onChange={(event) => setAvatar(event.target.files?.[0] ?? null)} />
            {preview ? <img className="upload-preview-image avatar-preview" src={preview} alt="头像预览" /> : <span>选择头像</span>}
          </label>
          <label className="modal-field">
            <span>姓名</span>
            <input aria-label="资料姓名" value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
          </label>
          <label className="modal-field">
            <span>手机号</span>
            <input aria-label="资料手机号" value={phone} onChange={(event) => setPhone(event.target.value)} />
          </label>
        </>
      )}
      <button className="modal-primary-button" onClick={submit} disabled={busy || (mode === "profile" && !currentUser)}>
        {mode === "login" ? "登录" : mode === "register" ? "注册" : "保存资料"}
      </button>
      {mode === "login" && (
        <button className="auth-switch-link" onClick={switchToRegister}>
          没有账号？注册
        </button>
      )}
      {mode === "register" && (
        <button className="auth-switch-link" onClick={() => setMode("login")}>
          已有账号？返回登录
        </button>
      )}
      {mode === "profile" && (
        <button className="auth-logout-button" onClick={logout}>
          退出登录
        </button>
      )}
      {message && <p className="modal-result">{message}</p>}
    </ModalShell>
  );
}

function BottomNav({ activeTab, onChange }: { activeTab: Tab; onChange: (tab: Tab) => void }) {
  return (
    <nav className="bottom-nav" aria-label="主导航">
      {navItems.map((item) => {
        const Icon = item.icon;
        return (
          <button
            className={activeTab === item.id ? "active" : ""}
            aria-label={item.label}
            key={item.id}
            onClick={() => onChange(item.id)}
          >
            <Icon size={20} />
            <span>{item.label}</span>
          </button>
        );
      })}
    </nav>
  );
}

function SectionHeading({
  title,
  action,
  actionLabel,
  onAction
}: {
  title: string;
  action?: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="section-heading">
      <h2>{title}</h2>
      {action && (
        <button aria-label={actionLabel ?? action} onClick={onAction}>
          {action}
          {action !== "+" && <ChevronRight size={15} />}
        </button>
      )}
    </div>
  );
}

function MetricTile({
  icon: Icon,
  label,
  value,
  accent
}: {
  icon: typeof Thermometer;
  label: string;
  value: string;
  accent: string;
}) {
  return (
    <div className="metric-tile">
      <Icon size={19} style={{ color: accent }} />
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}

function DeviceCard({
  device,
  icon: Icon,
  activeColor,
  onToggle
}: {
  device: Device;
  icon: typeof Lightbulb;
  activeColor: string;
  onToggle: (deviceId: string) => void;
}) {
  const active = isDeviceActive(device);
  const actionLabel = device.type === "camera" ? `查看${device.name}` : `${active ? "关闭" : "开启"}${device.name}`;

  return (
    <article className={`device-card ${active ? "active" : ""}`} aria-label={`${device.name}设备卡片`}>
      <div className={`device-visual device-visual-${device.type}`} aria-hidden="true">
        <span />
      </div>
      <Icon size={25} style={{ color: active ? activeColor : "#a6a7bd" }} />
      <strong>{device.name}</strong>
      <span className="device-state">
        {active ? "已开启" : "已关闭"}
        {device.brightness ? ` · ${device.brightness}%` : ""}
      </span>
      <button className="mini-switch-button" aria-label={actionLabel} onClick={() => onToggle(device.id)}>
        <span className={`mini-switch ${active ? "is-on" : ""}`}>
          <span />
        </span>
      </button>
    </article>
  );
}

function SceneButton({
  icon: Icon,
  label,
  color,
  active = false,
  onClick
}: {
  icon: typeof Home;
  label: string;
  color: string;
  active?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      className={`scene-button ${active ? "active" : ""}`}
      style={{ "--scene-color": color } as React.CSSProperties}
      onClick={onClick}
    >
      <Icon size={22} />
      <span>{label}</span>
    </button>
  );
}

function ScheduleRow({
  schedule,
  onDelete,
  onToggle
}: {
  schedule: LightSchedule;
  onDelete: () => void;
  onToggle: () => void;
}) {
  return (
    <div className="schedule-row">
      <Clock size={20} />
      <div>
        <strong>{`每天 ${schedule.start} - ${schedule.end}`}</strong>
        <span>{`${schedule.enabled ? "开启" : "已关闭"} · ${schedule.brightness}%`}</span>
      </div>
      <div className="schedule-actions">
        <button className="schedule-delete" aria-label={`删除 ${schedule.start} 定时`} onClick={onDelete}>
          <X size={14} />
        </button>
        <button className="mini-switch-button" aria-label={`${schedule.enabled ? "关闭" : "开启"} ${schedule.start} 定时`} onClick={onToggle}>
          <span className={`mini-switch ${schedule.enabled ? "is-on" : ""}`}>
            <span />
          </span>
        </button>
      </div>
    </div>
  );
}

function ObjectChip({
  icon: Icon,
  label,
  count,
  color,
  detail,
  onOpen
}: {
  icon: typeof UserCheck;
  label: string;
  count: number;
  color: string;
  detail: Exclude<SecurityDetail, "faces" | "objects" | "events" | null>;
  onOpen: (detail: SecurityDetail) => void;
}) {
  return (
    <button className="object-chip" aria-label={`查看${label}识别详情`} onClick={() => onOpen(detail)}>
      <span style={{ background: color }}>
        <Icon size={18} />
      </span>
      <div>
        <strong>{label}</strong>
        <small>{count}</small>
      </div>
      <ChevronRight size={15} />
    </button>
  );
}

function isDeviceActive(device: Device): boolean {
  return device.status === "on" || device.status === "online" || device.status === "open";
}

function makeEvent(type: string, title: string, detail: string, severity: EventItem["severity"]): EventItem {
  const now = new Date();
  const timestamp = now.toISOString().slice(0, 19).replace("T", " ");
  return {
    id: `${type}-${now.getTime()}`,
    type,
    title,
    detail,
    severity,
    timestamp
  };
}

function makeFallbackStats(range: StatsRange): StatsSummary {
  if (range === "week") {
    return {
      ...fallbackStats,
      range,
      energy_today_kwh: 36.4,
      energy_points: [
        { label: "一", value: 4.8 },
        { label: "二", value: 5.4 },
        { label: "三", value: 6.2 },
        { label: "四", value: 5.9 },
        { label: "五", value: 7.1 },
        { label: "六", value: 4.6 },
        { label: "日", value: 3.8 }
      ],
      usage: [
        { name: "客厅灯", hours: 18.2, color: "#7c4dff" },
        { name: "空调", hours: 26.4, color: "#5e7cff" }
      ]
    };
  }

  if (range === "month") {
    return {
      ...fallbackStats,
      range,
      energy_today_kwh: 142.6,
      energy_points: [
        { label: "1周", value: 32 },
        { label: "2周", value: 38 },
        { label: "3周", value: 41 },
        { label: "4周", value: 31 }
      ],
      usage: [
        { name: "客厅灯", hours: 72.5, color: "#7c4dff" },
        { name: "空调", hours: 96.2, color: "#5e7cff" },
        { name: "风扇", hours: 42.8, color: "#ff765e" }
      ]
    };
  }

  return fallbackStats;
}
