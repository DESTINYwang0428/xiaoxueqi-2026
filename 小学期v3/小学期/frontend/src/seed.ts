import type { DashboardSummary, StatsSummary } from "./types";

export const fallbackDashboard: DashboardSummary = {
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
    { id: "member-li", name: "李同学", role: "组员", authorized: true, avatar: "李", color: "#ff7a59" },
    { id: "member-guest", name: "访客", role: "未授权", authorized: false, avatar: "访", color: "#a6a7bd" }
  ],
  events: [
    {
      id: "event-1",
      type: "access",
      title: "人脸识别成功",
      detail: "张同学认证通过，入户门开启。",
      severity: "success",
      timestamp: "2026-07-06 09:21:35"
    },
    {
      id: "event-2",
      type: "recognition",
      title: "检测到灯泡",
      detail: "客厅摄像头识别到灯泡，自动生成开灯命令。",
      severity: "info",
      timestamp: "2026-07-06 09:18:00"
    },
    {
      id: "event-3",
      type: "security",
      title: "未授权人员尝试进入",
      detail: "陌生人识别失败，系统已记录告警。",
      severity: "warning",
      timestamp: "2026-07-06 09:12:00"
    }
  ],
  automation_rules: []
};

export const fallbackStats: StatsSummary = {
  range: "day",
  energy_today_kwh: 12.8,
  energy_points: [
    { label: "00", value: 0.8 },
    { label: "04", value: 1.7 },
    { label: "08", value: 1.2 },
    { label: "12", value: 2.6 },
    { label: "16", value: 2.1 },
    { label: "20", value: 1.8 },
    { label: "24", value: 1.4 }
  ],
  temperature_points: [
    { timestamp: "00:00", value: 23.0 },
    { timestamp: "04:00", value: 24.2 },
    { timestamp: "08:00", value: 25.0 },
    { timestamp: "12:00", value: 29.8 },
    { timestamp: "16:00", value: 27.5 },
    { timestamp: "20:00", value: 26.5 },
    { timestamp: "24:00", value: 28.1 }
  ],
  usage: [
    { name: "客厅灯", hours: 5.2, color: "#7c4dff" },
    { name: "风扇", hours: 3.1, color: "#ff765e" },
    { name: "空调", hours: 8.4, color: "#5e7cff" }
  ]
};
