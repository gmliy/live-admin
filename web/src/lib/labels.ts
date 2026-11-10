import type { ComponentProps } from "react";
import { Badge } from "../components/ui/badge";

type Tone = NonNullable<ComponentProps<typeof Badge>["tone"]>;

export function platformLabel(platform: string) {
  if (platform === "douyin") return "抖音";
  if (platform === "kuaishou") return "快手";
  return platform;
}

export function streamerStatusMeta(status: string): { label: string; tone: Tone } {
  switch (status) {
    case "recording":
      return { label: "录制中", tone: "info" };
    case "live":
      return { label: "直播中", tone: "success" };
    case "error":
      return { label: "异常", tone: "danger" };
    case "idle":
      return { label: "空闲", tone: "neutral" };
    default:
      return { label: status || "未知", tone: "neutral" };
  }
}

export function taskStatusMeta(status: string): { label: string; tone: Tone } {
  switch (status) {
    case "running":
      return { label: "进行中", tone: "info" };
    case "pending":
      return { label: "等待", tone: "neutral" };
    case "stopped":
      return { label: "已停止", tone: "neutral" };
    case "error":
      return { label: "失败", tone: "danger" };
    default:
      return { label: status || "未知", tone: "neutral" };
  }
}
