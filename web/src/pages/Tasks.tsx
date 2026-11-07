import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

type TaskRow = {
  id: number;
  streamer_id: number | null;
  status: string;
  log: string | null;
  started_at: string | null;
  ended_at: string | null;
};

export function TasksPage() {
  const { data: tasks = [] } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => api<TaskRow[]>("/tasks"),
    refetchInterval: 5000,
  });
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-2">实时任务</h1>
      <p className="text-sm text-muted-foreground mb-4">
        此处显示写入数据库的录制任务记录。当前 DouyinLiveRecorder 在宿主 tmux 中独立运行，尚未把每次开录/关播同步到本表，因此多为空。录制状态请以「主播管理」和录制器日志为准。
      </p>
      {tasks.length === 0 ? (
        <div className="border border-dashed border-border rounded-lg p-6 text-sm text-muted-foreground">
          暂无任务记录（属正常现象，不代表没有在录制）。
        </div>
      ) : (
        <table className="w-full text-sm border border-border rounded-lg overflow-hidden">
          <thead className="bg-muted">
            <tr>
              <th className="p-2 text-left">ID</th>
              <th className="p-2 text-left">主播</th>
              <th className="p-2 text-left">状态</th>
              <th className="p-2 text-left">时间</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map((t) => (
              <tr key={t.id} className="border-t border-border">
                <td className="p-2">{t.id}</td>
                <td className="p-2">{t.streamer_id ?? "—"}</td>
                <td className="p-2">{t.status}</td>
                <td className="p-2 text-xs text-muted-foreground">
                  {t.started_at ? new Date(t.started_at).toLocaleString("zh-CN") : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
