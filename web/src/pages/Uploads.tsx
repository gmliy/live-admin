import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { formatBytes } from "../lib/storageLocation";
import { Button } from "../components/ui/button";

type UploadFilter = "all" | "active" | "done" | "failed";

type Job = {
  id: number;
  file_id: number;
  file_name?: string;
  size_bytes: number;
  bytes_uploaded: number;
  bytes_total: number;
  progress_percent: number;
  status: string;
  status_label: string;
  success: boolean;
  retry_count: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
};

const FILTER_TABS: { id: UploadFilter; label: string }[] = [
  { id: "all", label: "全部" },
  { id: "active", label: "进行中" },
  { id: "done", label: "已成功" },
  { id: "failed", label: "失败" },
];

function statusBadge(j: Job) {
  if (j.success) return "bg-emerald-50 text-emerald-700 border-emerald-100";
  if (j.status === "failed") return "bg-red-50 text-red-700 border-red-100";
  if (j.status === "uploading") return "bg-sky-50 text-sky-700 border-sky-100";
  return "bg-zinc-50 text-zinc-600 border-zinc-100";
}

function ProgressBar({ percent, active }: { percent: number; active?: boolean }) {
  return (
    <div className="w-full h-1.5 bg-muted rounded-full overflow-hidden">
      <div
        className={`h-full rounded-full transition-all duration-300 ${active ? "bg-foreground/80" : "bg-foreground"}`}
        style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
      />
    </div>
  );
}

export function UploadsPage() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<UploadFilter>("all");
  const [toast, setToast] = useState<string | null>(null);
  const { data: jobs = [], isLoading } = useQuery({
    queryKey: ["uploads", filter],
    queryFn: () => api<Job[]>(`/uploads?filter=${filter}`),
    refetchInterval: (q) => {
      const list = q.state.data;
      if (list?.some((j) => j.status === "pending" || j.status === "uploading")) return 2000;
      return 8000;
    },
  });

  const retry = useMutation({
    mutationFn: (id: number) => api(`/uploads/${id}/retry`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["uploads"] }),
  });

  const remove = useMutation({
    mutationFn: (id: number) => api<{ ok: boolean }>(`/uploads/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["uploads"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: (e: Error) => {
      setToast(e.message || "删除失败");
      window.setTimeout(() => setToast(null), 4000);
    },
  });

  function onDelete(j: Job) {
    if (j.status === "uploading") {
      setToast("上传进行中，请稍后再删除");
      window.setTimeout(() => setToast(null), 3000);
      return;
    }
    const msg = j.status === "pending" ? "确定取消并删除该排队任务？" : "确定删除该上传记录？（不会删除文件库中的文件）";
    if (confirm(msg)) remove.mutate(j.id);
  }

  return (
    <div className="page-shell">
      <header className="mb-6">
        <h1 className="page-title">上传到 R2</h1>
        <p className="page-subtitle">仅显示手动提交的上传任务；删除任务不会删除本地录制文件。</p>
      </header>

      {toast && (
        <p className="mb-4 text-sm surface-card px-3 py-2 text-red-600" role="status">
          {toast}
        </p>
      )}

      <div className="flex flex-wrap gap-1 p-1 rounded-xl bg-muted/60 mb-6 w-fit max-w-full">
        {FILTER_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`seg-btn min-h-10 ${filter === tab.id ? "seg-btn-active" : "seg-btn-idle"}`}
            onClick={() => setFilter(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {isLoading && <p className="text-muted-foreground text-sm">加载中…</p>}

      {!isLoading && jobs.length === 0 && (
        <div className="surface-card p-8 text-center text-sm text-muted-foreground">
          <p className="text-foreground font-medium mb-1">暂无上传任务</p>
          <p>请先在「文件库」勾选文件并点击「上传到 R2」。</p>
        </div>
      )}

      <ul className="space-y-3">
        {jobs.map((j) => (
          <li key={j.id} className="surface-card p-4 space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0 flex-1">
                <p className="font-medium truncate text-foreground">{j.file_name || `文件 #${j.file_id}`}</p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {formatBytes(j.bytes_total || j.size_bytes)}
                  {j.retry_count > 0 ? ` · 重试 ${j.retry_count} 次` : ""}
                </p>
              </div>
              <span
                className={`inline-flex items-center self-start text-xs font-medium px-2.5 py-1 rounded-full border ${statusBadge(j)}`}
              >
                {j.status_label}
              </span>
            </div>

            <div className="space-y-1.5">
              <ProgressBar percent={j.progress_percent} active={j.status === "uploading" || j.status === "pending"} />
              <p className="text-xs text-muted-foreground">
                {j.status === "pending" && "等待处理 · 0%"}
                {j.status === "uploading" &&
                  `已传 ${formatBytes(j.bytes_uploaded)} / ${formatBytes(j.bytes_total)} · ${j.progress_percent}%`}
                {j.status === "done" && `完成于 ${new Date(j.updated_at).toLocaleString("zh-CN")}`}
                {j.status === "failed" &&
                  `未完成${j.progress_percent > 0 ? ` · 约 ${j.progress_percent}%` : ""}`}
              </p>
            </div>

            {j.last_error && (
              <p className="text-xs text-red-600 bg-red-50/80 rounded-lg px-2 py-1.5 break-all" role="alert">
                {j.last_error}
              </p>
            )}

            <div className="flex flex-wrap gap-2 pt-1">
              {j.status === "failed" && (
                <Button type="button" variant="outline" className="min-h-10" disabled={retry.isPending} onClick={() => retry.mutate(j.id)}>
                  重新上传
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                className="min-h-10 text-muted-foreground hover:text-red-600"
                disabled={remove.isPending || j.status === "uploading"}
                onClick={() => onDelete(j)}
              >
                删除任务
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
