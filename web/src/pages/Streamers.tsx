import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";

type Streamer = {
  id: number;
  name: string;
  platform: string;
  url: string;
  quality: string;
  enabled: boolean;
  status: string;
};

type StopDetail = {
  ok: boolean;
  phase: string;
  message: string;
  ingested_files: number;
  agent_configured?: boolean;
};

type StopResponse = Streamer & { stop: StopDetail };

type RowUi = { label: string; tone: "muted" | "ok" | "err" };

export function StreamersPage() {
  const qc = useQueryClient();
  const { data: streamers = [] } = useQuery({
    queryKey: ["streamers"],
    queryFn: () => api<Streamer[]>("/streamers"),
  });
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("douyin");
  const [rowUi, setRowUi] = useState<Record<number, RowUi>>({});

  const create = useMutation({
    mutationFn: () =>
      api<Streamer>("/streamers", {
        method: "POST",
        body: JSON.stringify({ name, url, platform, quality: "origin", enabled: true }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["streamers"] });
      setName("");
      setUrl("");
    },
  });

  async function onStart(s: Streamer) {
    await api(`/streamers/${s.id}/start`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["streamers"] });
    setRowUi((u) => ({ ...u, [s.id]: { label: "", tone: "muted" } }));
  }

  async function onStop(s: Streamer) {
    setRowUi((u) => ({ ...u, [s.id]: { label: "停止中…", tone: "muted" } }));
    try {
      const res = await api<StopResponse>(`/streamers/${s.id}/stop`, { method: "POST" });
      const stop = res.stop;
      if (!stop.ok) {
        setRowUi((u) => ({ ...u, [s.id]: { label: stop.message || "停止失败", tone: "err" } }));
      } else if (stop.agent_configured === false) {
        setRowUi((u) => ({
          ...u,
          [s.id]: { label: stop.message, tone: "muted" },
        }));
      } else if (stop.ingested_files > 0) {
        setRowUi((u) => ({
          ...u,
          [s.id]: { label: `已入库 ${stop.ingested_files} 个文件`, tone: "ok" },
        }));
      } else {
        setRowUi((u) => ({ ...u, [s.id]: { label: stop.message || "已停止", tone: "ok" } }));
      }
      qc.invalidateQueries({ queryKey: ["streamers"] });
      qc.invalidateQueries({ queryKey: ["files"] });
    } catch (e) {
      const msg = e instanceof Error ? e.message : "停止失败";
      setRowUi((u) => ({ ...u, [s.id]: { label: msg, tone: "err" } }));
    }
  }

  function onAdd(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold mb-4">主播管理</h1>
      <form onSubmit={onAdd} className="flex flex-wrap gap-2 mb-6">
        <input className="border border-border rounded-md px-3 py-2" placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <input className="border border-border rounded-md px-3 py-2 flex-1 min-w-[200px]" placeholder="直播间 URL" value={url} onChange={(e) => setUrl(e.target.value)} />
        <select className="border border-border rounded-md px-3 py-2" value={platform} onChange={(e) => setPlatform(e.target.value)}>
          <option value="douyin">抖音</option>
          <option value="kuaishou">快手</option>
        </select>
        <Button type="submit">添加</Button>
      </form>
      <div className="hidden md:block">
      <table className="w-full text-sm border border-border rounded-lg overflow-hidden">
        <thead className="bg-muted">
          <tr>
            <th className="text-left p-2">名称</th>
            <th className="text-left p-2">平台</th>
            <th className="text-left p-2">状态</th>
            <th className="p-2">操作</th>
          </tr>
        </thead>
        <tbody>
          {streamers.map((s) => {
            const ui = rowUi[s.id];
            return (
              <tr key={s.id} className="border-t border-border">
                <td className="p-2">{s.name}</td>
                <td className="p-2">{s.platform}</td>
                <td className="p-2">
                  <div>{s.status}</div>
                  {ui?.label && (
                    <div
                      className={
                        ui.tone === "err"
                          ? "text-red-500 text-xs mt-0.5"
                          : ui.tone === "ok"
                            ? "text-green-600 dark:text-green-400 text-xs mt-0.5"
                            : "text-muted-foreground text-xs mt-0.5"
                      }
                    >
                      {ui.label}
                    </div>
                  )}
                </td>
                <td className="p-2 text-center">
                  {s.status === "recording" || s.enabled ? (
                    <Button
                      type="button"
                      variant="ghost"
                      disabled={ui?.label === "停止中…"}
                      onClick={() => (s.status === "recording" ? onStop(s) : onStart(s))}
                    >
                      {ui?.label === "停止中…" ? "停止中" : s.status === "recording" ? "停止" : "开始"}
                    </Button>
                  ) : (
                    <Button type="button" variant="ghost" onClick={() => onStart(s)}>
                      开始
                    </Button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      </div>
      <ul className="md:hidden space-y-3">
        {streamers.map((s) => {
          const ui = rowUi[s.id];
          return (
            <li key={s.id} className="border border-border rounded-lg p-3">
              <p className="font-medium">{s.name}</p>
              <p className="text-xs text-muted-foreground">{s.platform} · {s.status}</p>
              {ui?.label && (
                <p className={`text-xs mt-1 ${ui.tone === "err" ? "text-red-500" : ui.tone === "ok" ? "text-green-600" : ""}`}>
                  {ui.label}
                </p>
              )}
              <Button
                type="button"
                className="mt-2 min-h-11 w-full"
                variant="ghost"
                disabled={ui?.label === "停止中…"}
                onClick={() => (s.status === "recording" ? onStop(s) : onStart(s))}
              >
                {ui?.label === "停止中…" ? "停止中" : s.status === "recording" ? "停止" : "开始"}
              </Button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
