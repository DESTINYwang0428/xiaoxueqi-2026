export type Device = {
  id: string;
  name: string;
  type: string;
  room: string;
  status: string;
  brightness: number | null;
  power_watts: number;
};

export type UserProfile = {
  id: string;
  username: string;
  display_name: string;
  phone: string;
  avatar_path?: string;
  avatar_url?: string;
};

export type Member = {
  id: string;
  name: string;
  role: string;
  gender?: string;
  phone?: string;
  authorized: boolean;
  face_token?: string;
  avatar: string;
  color: string;
  photo_path?: string;
  photo_url?: string;
  created_at?: string;
  updated_at?: string;
};

export type EventItem = {
  id: string;
  type: string;
  title: string;
  detail: string;
  severity: "info" | "success" | "warning" | "error";
  timestamp: string;
};

export type DashboardSummary = {
  recognition_mode: string;
  home_status: {
    temperature: number;
    light: string;
    light_brightness: number;
    door: string;
    window: string;
    fan: string;
    air_quality: string;
    offline: boolean;
  };
  devices: Record<string, Device>;
  members: Member[];
  events: EventItem[];
  automation_rules: Array<{
    id: string;
    name: string;
    description: string;
    enabled: boolean;
  }>;
};

export type StatsSummary = {
  range: string;
  selected_date?: string;
  energy_today_kwh: number;
  energy_points: Array<{ label: string; value: number }>;
  temperature_points: Array<{ timestamp: string; value: number }>;
  usage: Array<{ name: string; hours: number; color: string }>;
};
