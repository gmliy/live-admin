import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Badge } from "../components/ui/badge";
import { EmptyState, PageHeader } from "../components/ui/page";
import { taskStatusMeta } from "../lib/labels";

type TaskRow = {
  id: number;
  streamer_id: number | null;
  status: string;
  log: string | null;
  started_at: string | null;
  ended_at: string | null;
};

type Filter = "all" | "running" | "error";

const TABS: { id: Filter; label: string }[] = [
  { id: "all", label: "全部" },
  { id: "running", label: "进行中" },
  { id: "error", label: "失败" },
];

function when(value: string | null) {
  return value ? new Date(value).toLocaleString("zh-CN") : "—";
}

export function TasksPage() {
  const [filter, setFilter] = useState<Filter>("all");
  const { data: tasks = [], isLoading, isError } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => api<TaskRow[]>("/tasks"),
    refetchInterval: 5000,
  });
  const shown = useMemo(() => {
    if (filter === "running") return tasks.filter((t) => t.status === "running" || t.status === "pending");
    if (filter === "error") return tasks.filter((t) => t.status === "error");
    return tasks;
  }, [tasks, filter]);

  return (
    <div className="page-shell">
      <PageHeader
        title="录制任务"
        description="这里是写入数据库的任务记录。宿主里的 DouyinLiveRecorder 目前不会把每次开录同步进这张表，所以为空不代表没有在录。正在录的主播请看直播监控。"
      />

      <div className="flex flex-wrap gap-1 p-1 rounded-xl bg-muted/70 mb-4 w-full sm:w-fit">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`seg-btn flex-1 sm:flex-none ${filter === tab.id ? "seg-btn-active" : "seg-btn-idle"}`}
            onClick={() => setFilter(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {isLoading && <p className="text-sm text-muted-foreground">加载中…</p>}
      {isError && <p className="text-sm text-red-600">任务列表加载失败</p>}

      {!isLoading && shown.length === 0 && (
        <EmptyState title={tasks.length === 0 ? "暂无任务记录" : "这个筛选下没有记录"}>
          {tasks.length === 0 ? "属正常现象，不代表没有在录制。" : "换一个筛选查看其他状态。"}
        </EmptyState>
      )}

      {shown.length > 0 && (
        <>
          <div className="hidden md:block overflow-x-auto surface-card">
            <table className="w-full text-sm min-w-[640px]">
              <thead className="text-muted-foreground border-b border-border">
                <tr>
                  <th className="text-left font-medium p-3">ID</th>
                  <th className="text-left font-medium p-3">主播</th>
                  <th className="text-left font-medium p-3">状态</th>
                  <th className="text-left font-medium p-3">开始</th>
                  <th className="text-left font-medium p-3">结束</th>
                  <th className="text-left font-medium p-3">记录</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((t) => {
                  const meta = taskStatusMeta(t.status);
                  return (
                    <tr key={t.id} className="border-t border-border align-top">
                      <td className="p-3">{t.id}</td>
                      <td className="p-3">{t.streamer_id ?? "—"}</td>
                      <td className="p-3"><Badge tone={meta.tone}>{meta.label}</Badge></td>
                      <td className="p-3 text-muted-foreground">{when(t.started_at)}</td>
                      <td className="p-3 text-muted-foreground">{when(t.ended_at)}</td>
                      <td className="p-3 text-xs break-all max-w-xs">{t.log || "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <ul className="md:hidden space-y-3">
            {shown.map((t) => {
              const meta = taskStatusMeta(t.status);
              return (
                <li key={t.id} className="surface-card p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-medium">任务 {t.id}</p>
                    <Badge tone={meta.tone}>{meta.label}</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">主播 {t.streamer_id ?? "—"}</p>
                  <p className="text-xs text-muted-foreground">开始 {when(t.started_at)}</p>
                  <p className="text-xs text-muted-foreground">结束 {when(t.ended_at)}</p>
                  {t.log && <p className="text-xs break-all">{t.log}</p>}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}
