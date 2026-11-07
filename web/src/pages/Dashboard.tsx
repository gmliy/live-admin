import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

type Stats = {
  disk_used_bytes: number;
  disk_total_bytes: number;
  streamers: number;
  files: number;
  uploads_pending: number;
  uploads_failed: number;
};

export function DashboardPage() {
  const { data } = useQuery({
    queryKey: ["stats"],
    queryFn: () => api<Stats>("/system/stats"),
    refetchInterval: 10_000,
  });
  const usedGb = data ? (data.disk_used_bytes / 1024 ** 3).toFixed(2) : "—";
  const totalGb = data ? (data.disk_total_bytes / 1024 ** 3).toFixed(2) : "—";
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-4">仪表盘</h1>
      <div className="grid gap-4 md:grid-cols-3">
        {[
          ["主播", data?.streamers ?? "—"],
          ["录制文件", data?.files ?? "—"],
          ["待上传", data?.uploads_pending ?? "—"],
          ["上传失败", data?.uploads_failed ?? "—"],
          ["磁盘已用 (GB)", `${usedGb} / ${totalGb}`],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg border border-border bg-card p-4">
            <p className="text-sm text-muted-foreground">{k}</p>
            <p className="text-2xl font-semibold mt-1">{v}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
