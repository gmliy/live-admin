import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

type Stats = {
  disk_used_bytes: number;
  disk_total_bytes: number;
  streamers: number;
  files: number;
  uploads_pending: number;
  uploads_failed: number;
  scanner_last_run?: string | null;
  scanner_last_error?: string | null;
  recordings_dir_file_count?: number;
  recordings_dir?: string;
};

export function DashboardPage() {
  const { data } = useQuery({
    queryKey: ["stats"],
    queryFn: () => api<Stats>("/system/stats"),
    refetchInterval: 10_000,
  });
  const usedGb = data ? (data.disk_used_bytes / 1024 ** 3).toFixed(2) : "—";
  const totalGb = data ? (data.disk_total_bytes / 1024 ** 3).toFixed(2) : "—";
  const cards = [
    ["主播", data?.streamers ?? "—"],
    ["库内文件", data?.files ?? "—"],
    ["磁盘媒体", data?.recordings_dir_file_count ?? "—"],
    ["待上传", data?.uploads_pending ?? "—"],
    ["上传失败", data?.uploads_failed ?? "—"],
    ["磁盘已用 (GB)", `${usedGb} / ${totalGb}`],
    [
      "最近扫描",
      data?.scanner_last_run ? new Date(data.scanner_last_run).toLocaleString("zh-CN") : "—",
    ],
  ];
  return (
    <div className="max-w-full overflow-x-hidden">
      <h1 className="text-xl md:text-2xl font-semibold mb-4">仪表盘</h1>
      {data?.scanner_last_error && (
        <p className="text-sm text-red-500 mb-3 break-all">扫描错误：{data.scanner_last_error}</p>
      )}
      <div className="grid gap-3 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map(([k, v]) => (
          <div key={k} className="rounded-lg border border-border bg-card p-4">
            <p className="text-sm text-muted-foreground">{k}</p>
            <p className="text-xl md:text-2xl font-semibold mt-1 break-all">{v}</p>
          </div>
        ))}
      </div>
      {data?.recordings_dir && (
        <p className="text-xs text-muted-foreground mt-4 break-all">扫描目录：{data.recordings_dir}</p>
      )}
    </div>
  );
}
