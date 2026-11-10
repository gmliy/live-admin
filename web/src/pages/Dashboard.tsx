import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { Badge } from "../components/ui/badge";
import { EmptyState, PageHeader, Panel } from "../components/ui/page";
import { platformLabel, streamerStatusMeta } from "../lib/labels";
import { formatBytes, storageLocationLabel } from "../lib/storageLocation";

type Stats = {
  disk_used_bytes: number;
  disk_total_bytes: number;
  disk_free_bytes?: number;
  streamers: number;
  files: number;
  uploads_pending: number;
  uploads_failed: number;
  scanner_last_run?: string | null;
  scanner_last_error?: string | null;
  recordings_dir_file_count?: number;
  recordings_in_progress_count?: number;
  recordings_dir?: string;
};

type Streamer = {
  id: number;
  name: string;
  platform: string;
  status: string;
  enabled: boolean;
};

type FileRow = {
  id: number;
  display_name?: string;
  path: string;
  size_bytes: number;
  storage_location: string;
  sealed: boolean;
  created_at?: string;
};

type Job = {
  id: number;
  file_name?: string;
  file_id: number;
  status: string;
  status_label: string;
  last_error: string | null;
  updated_at: string;
};

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="surface-card p-4 min-w-0">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold tracking-tight break-all">{value}</p>
      {hint && <p className="mt-1 text-xs text-muted-foreground break-all">{hint}</p>}
    </div>
  );
}

export function DashboardPage() {
  const stats = useQuery({
    queryKey: ["stats"],
    queryFn: () => api<Stats>("/system/stats"),
    refetchInterval: 10_000,
  });
  const streamers = useQuery({
    queryKey: ["streamers"],
    queryFn: () => api<Streamer[]>("/streamers"),
    refetchInterval: 10_000,
  });
  const files = useQuery({
    queryKey: ["files", "recent"],
    queryFn: () => api<FileRow[]>("/files?limit=8"),
    refetchInterval: 15_000,
  });
  const failed = useQuery({
    queryKey: ["uploads", "failed"],
    queryFn: () => api<Job[]>("/uploads?filter=failed"),
    refetchInterval: 15_000,
  });

  const data = stats.data;
  const used = data?.disk_used_bytes ?? 0;
  const total = data?.disk_total_bytes ?? 0;
  const pct = total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0;
  const active = (streamers.data ?? []).filter((s) => s.status === "recording" || s.status === "live");
  const issues: string[] = [];
  if (data?.scanner_last_error) issues.push(`扫描：${data.scanner_last_error}`);
  for (const job of (failed.data ?? []).slice(0, 5)) {
    issues.push(`${job.file_name || `文件 #${job.file_id}`}：${job.last_error || job.status_label}`);
  }

  return (
    <div className="page-shell space-y-6">
      <PageHeader title="总览" description="直播、录制文件和存储的当前状态。数字都来自正在运行的接口。" />

      {stats.isError && (
        <p className="text-sm text-red-600 surface-card px-3 py-2" role="alert">
          系统状态接口不可用，请确认 API 与数据库。
        </p>
      )}

      <section className="grid gap-3 grid-cols-1 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="正在写入" value={data ? String(data.recordings_in_progress_count ?? 0) : "—"} hint="磁盘上未封口的录制分段" />
        <Stat label="监测主播" value={data ? String(data.streamers) : "—"} hint={`标记为直播或录制 ${active.length}`} />
        <Stat label="库内文件" value={data ? String(data.files) : "—"} hint={`目录已完成 ${data?.recordings_dir_file_count ?? "—"}`} />
        <Stat
          label="磁盘使用"
          value={data ? `${pct}%` : "—"}
          hint={data ? `${formatBytes(used)} / ${formatBytes(total)}` : undefined}
        />
      </section>

      {data && (
        <div className="h-1.5 rounded-full bg-muted overflow-hidden" aria-hidden>
          <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-5">
        <Panel className="lg:col-span-3 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-medium">实时监控</h2>
            <Link to="/streamers" className="text-sm text-primary hover:underline">
              全部主播
            </Link>
          </div>
          {streamers.isLoading && <p className="text-sm text-muted-foreground">加载中…</p>}
          {streamers.isError && <p className="text-sm text-red-600">主播列表加载失败</p>}
          {!streamers.isLoading && active.length === 0 && (
            <EmptyState title="当前没有标记为直播或录制中的主播">
              若磁盘上仍有正在写入的分段，以「正在写入」为准。主播状态以直播监控页为准。
            </EmptyState>
          )}
          <ul className="space-y-2">
            {active.map((s) => {
              const meta = streamerStatusMeta(s.status);
              return (
                <li key={s.id} className="flex items-center justify-between gap-3 rounded-lg border border-border px-3 py-2.5">
                  <div className="min-w-0">
                    <p className="font-medium truncate">{s.name}</p>
                    <p className="text-xs text-muted-foreground">{platformLabel(s.platform)}{s.enabled ? "" : " · 未监测"}</p>
                  </div>
                  <Badge tone={meta.tone}>{meta.label}</Badge>
                </li>
              );
            })}
          </ul>
        </Panel>

        <Panel className="lg:col-span-2 space-y-3">
          <h2 className="text-sm font-medium">运行状态</h2>
          <ul className="text-sm space-y-2">
            <li className="flex justify-between gap-3">
              <span className="text-muted-foreground">API</span>
              <Badge tone={stats.isError ? "danger" : stats.isSuccess ? "success" : "neutral"}>
                {stats.isError ? "不可用" : stats.isSuccess ? "正常" : "检查中"}
              </Badge>
            </li>
            <li className="flex justify-between gap-3">
              <span className="text-muted-foreground">数据库</span>
              <Badge tone={stats.isSuccess ? "success" : stats.isError ? "danger" : "neutral"}>
                {stats.isSuccess ? "已连接" : stats.isError ? "查询失败" : "检查中"}
              </Badge>
            </li>
            <li className="flex justify-between gap-3">
              <span className="text-muted-foreground">文件扫描</span>
              <span className="text-right">
                {data?.scanner_last_run ? new Date(data.scanner_last_run).toLocaleString("zh-CN") : "尚未运行"}
              </span>
            </li>
            <li className="flex justify-between gap-3">
              <span className="text-muted-foreground">上传队列</span>
              <span>待处理 {data?.uploads_pending ?? "—"} · 失败 {data?.uploads_failed ?? "—"}</span>
            </li>
          </ul>
          {data?.recordings_dir && <p className="text-xs text-muted-foreground break-all">目录 {data.recordings_dir}</p>}
        </Panel>
      </div>

      <Panel className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-medium">最近文件</h2>
          <Link to="/files" className="text-sm text-primary hover:underline">
            文件库
          </Link>
        </div>
        {files.isLoading && <p className="text-sm text-muted-foreground">加载中…</p>}
        {!files.isLoading && (files.data ?? []).length === 0 && <EmptyState title="还没有入库文件" />}
        <ul className="divide-y divide-border">
          {(files.data ?? []).map((f) => (
            <li key={f.id} className="py-3 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="font-medium truncate">{f.display_name || f.path.split("/").pop()}</p>
                <p className="text-xs text-muted-foreground">
                  {formatBytes(f.size_bytes)} · {storageLocationLabel(f.storage_location)}
                  {f.sealed ? " · 已封口" : " · 未封口"}
                  {f.created_at ? ` · ${new Date(f.created_at).toLocaleString("zh-CN")}` : ""}
                </p>
              </div>
              <Badge tone={f.sealed ? "success" : "warning"}>{f.sealed ? "可操作" : "写入中"}</Badge>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-medium">近期异常</h2>
          <Link to="/uploads" className="text-sm text-primary hover:underline">
            上传记录
          </Link>
        </div>
        {issues.length === 0 ? (
          <EmptyState title="没有扫描错误，失败上传列表为空" />
        ) : (
          <ul className="space-y-2">
            {issues.map((line) => (
              <li key={line} className="text-sm text-red-700 bg-red-50 border border-red-100 rounded-lg px-3 py-2 break-all">
                {line}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
