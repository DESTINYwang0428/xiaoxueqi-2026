import type { DashboardSummary, Device, Member, StatsSummary, UserProfile } from "./types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");
const USER_STORAGE_KEY = "smart-home-current-user";
let activeUserId = "";

function apiUrl(path: string) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export function setApiUserId(userId: string) {
  activeUserId = userId;
}

function getApiUserId() {
  if (activeUserId) return activeUserId;
  if (typeof window === "undefined") return "";
  try {
    const stored = window.localStorage.getItem(USER_STORAGE_KEY);
    const parsed = stored ? (JSON.parse(stored) as Partial<UserProfile>) : null;
    return parsed?.id ?? "";
  } catch {
    return "";
  }
}

function authHeaders(headers: Record<string, string> = {}) {
  const userId = getApiUserId();
  return userId ? { ...headers, "X-User-Id": userId } : headers;
}

export async function getDashboard(): Promise<DashboardSummary> {
  const response = await fetch(apiUrl("/api/dashboard/summary"), { headers: authHeaders() });
  if (!response.ok) {
    throw new Error("dashboard request failed");
  }
  return response.json();
}

export async function getStats(range = "day", selectedDate = ""): Promise<StatsSummary> {
  const search = new URLSearchParams({ range });
  if (selectedDate) {
    search.set("date", selectedDate);
  }
  const response = await fetch(apiUrl(`/api/stats/summary?${search.toString()}`), { headers: authHeaders() });
  if (!response.ok) {
    throw new Error("stats request failed");
  }
  return response.json();
}

export async function addDevice(payload: Pick<Device, "name" | "type" | "room" | "status" | "brightness" | "power_watts">) {
  const response = await fetch(apiUrl("/api/devices"), {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    throw new Error("device add request failed");
  }
  return response.json();
}

export async function deleteDevice(deviceId: string) {
  const response = await fetch(apiUrl(`/api/devices/${deviceId}`), { method: "DELETE", headers: authHeaders() });
  if (!response.ok) {
    throw new Error("device delete request failed");
  }
  return response.json();
}

export async function getMembers(): Promise<Member[]> {
  const response = await fetch(apiUrl("/api/members"), { headers: authHeaders() });
  if (!response.ok) {
    throw new Error("members request failed");
  }
  const data = await response.json();
  return data.members ?? [];
}

export async function deleteMember(memberId: string) {
  const response = await fetch(apiUrl(`/api/members/${memberId}`), { method: "DELETE", headers: authHeaders() });
  if (!response.ok) {
    throw new Error("member delete request failed");
  }
  return response.json();
}

export async function registerUser(payload: { username: string; password: string; display_name: string; phone?: string }): Promise<UserProfile> {
  const response = await fetch(apiUrl("/api/auth/register"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    throw new Error("register request failed");
  }
  const data = await response.json();
  return data.user;
}

export async function loginUser(payload: { username: string; password: string }): Promise<UserProfile> {
  const response = await fetch(apiUrl("/api/auth/login"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    throw new Error("login request failed");
  }
  const data = await response.json();
  return data.user;
}

export async function updateProfile({
  userId,
  displayName,
  phone,
  avatar
}: {
  userId: string;
  displayName: string;
  phone: string;
  avatar?: Blob | null;
}): Promise<UserProfile> {
  const formData = new FormData();
  formData.append("user_id", userId);
  formData.append("display_name", displayName);
  formData.append("phone", phone);
  if (avatar) {
    formData.append("avatar", avatar, avatar instanceof File ? avatar.name : `avatar-${Date.now()}.jpg`);
  }
  const response = await fetch(apiUrl("/api/profile"), {
    method: "POST",
    headers: authHeaders(),
    body: formData
  });
  if (!response.ok) {
    throw new Error("profile update request failed");
  }
  const data = await response.json();
  return data.user;
}

export async function sendDeviceCommand(device: string, action: string, value?: number) {
  const response = await fetch(apiUrl(`/api/devices/${device}/commands`), {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({
      device,
      action,
      value,
      reason: "remote_control"
    })
  });
  if (!response.ok) {
    throw new Error("command request failed");
  }
  return response.json();
}

export async function runFaceRecognition(faceToken: string) {
  const response = await fetch(apiUrl("/api/recognition/face"), {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ face_token: faceToken, camera_id: "door-camera" })
  });
  if (!response.ok) {
    throw new Error("face recognition failed");
  }
  return response.json();
}

export async function analyzeCameraImage(image: Blob, cameraId = "local-browser-camera", target?: string) {
  const formData = new FormData();
  formData.append("camera_id", cameraId);
  if (target) {
    formData.append("target", target);
  }
  formData.append("image", image, `${cameraId}-${Date.now()}.jpg`);

  const response = await fetch(apiUrl("/api/recognition/analyze-image"), {
    method: "POST",
    headers: authHeaders(),
    body: formData
  });
  if (!response.ok) {
    throw new Error("camera image recognition failed");
  }
  return response.json();
}

export async function uploadYoloObjectSample({
  image,
  label,
  split,
  bbox = "0.25,0.25,0.5,0.5"
}: {
  image: Blob;
  label: string;
  split: string;
  bbox?: string;
}) {
  const formData = new FormData();
  formData.append("label", label);
  formData.append("split", split);
  formData.append("bbox", bbox);
  formData.append("image", image, `${label}-${split}-${Date.now()}.jpg`);

  const response = await fetch(apiUrl("/api/yolo/datasets/object-samples"), {
    method: "POST",
    headers: authHeaders(),
    body: formData
  });
  if (!response.ok) {
    throw new Error("yolo sample upload failed");
  }
  return response.json();
}

export async function enrollFaceSample({
  images,
  name,
  faceToken,
  gender = "",
  phone = "",
  authorized = true,
  cameraId = "door-camera"
}: {
  images: Blob[];
  name: string;
  faceToken: string;
  gender?: string;
  phone?: string;
  authorized?: boolean;
  cameraId?: string;
}) {
  const formData = new FormData();
  formData.append("name", name);
  formData.append("gender", gender);
  formData.append("phone", phone);
  formData.append("authorized", String(authorized));
  formData.append("face_token", faceToken);
  formData.append("camera_id", cameraId);
  images.forEach((image, index) => {
    formData.append("images", image, image instanceof File ? image.name : `${faceToken || "face"}-${index + 1}-${Date.now()}.jpg`);
  });

  const response = await fetch(apiUrl("/api/recognition/faces/enroll"), {
    method: "POST",
    headers: authHeaders(),
    body: formData
  });
  if (!response.ok) {
    throw new Error("face enrollment failed");
  }
  return response.json();
}

export async function identifyFaceImage({
  image,
  faceToken,
  cameraId = "door-camera"
}: {
  image: Blob;
  faceToken?: string;
  cameraId?: string;
}) {
  const formData = new FormData();
  formData.append("camera_id", cameraId);
  if (faceToken) {
    formData.append("face_token", faceToken);
  }
  formData.append("image", image, image instanceof File ? image.name : `${cameraId}-${Date.now()}.jpg`);

  const response = await fetch(apiUrl("/api/recognition/faces/identify"), {
    method: "POST",
    headers: authHeaders(),
    body: formData
  });
  if (!response.ok) {
    throw new Error("face identification failed");
  }
  return response.json();
}
