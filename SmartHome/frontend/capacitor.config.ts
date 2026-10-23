import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.school.smarthome",
  appName: "智能家居",
  webDir: "dist",
  server: {
    cleartext: true
  }
};

export default config;
