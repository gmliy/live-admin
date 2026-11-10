import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api } from "../lib/api";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { EmptyState, PageHeader, Panel } from "../components/ui/page";
import { Sheet } from "../components/ui/sheet";
import { platformLabel, streamerStatusMeta } from "../lib/labels";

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

function StreamerActions({
  s,
  ui,
  onStart,
  onStop,
  onEdit,
  onDelete,
}: {
  s: Streamer;
  ui?: RowUi;
  onStart: (s: Streamer) => void;
  onStop: (s: Streamer) => void;
  onEdit: (s: Streamer) => void;
  onDelete: (s: Streamer) => void;
}) {
  const stopping = ui?.label === "停止中…";
  return (
    <div className="flex flex-wrap gap-1 justify-end">
      {s.status === "recording" || s.enabled ? (
        <Button
          type="button"
          variant="ghost"
          className="min-h-11"
          disabled={stopping}
          onClick={() => (s.status === "recording" ? onStop(s) : onStart(s))}
        >
          {stopping ? "停止中" : s.status === "recording" ? "停止" : "开始"}
        </Button>
      ) : (
        <Button type="button" variant="ghost" className="min-h-11" onClick={() => onStart(s)}>
          开始
        </Button>
      )}
      <Button type="button" variant="ghost" className="min-h-11" onClick={() => onEdit(s)}>
        编辑
      </Button>
      <Button type="button" variant="ghost" className="min-h-11 text-red-600" onClick={() => onDelete(s)}>
        删除
      </Button>
    </div>
  );
}

export function StreamersPage() {
  const qc = useQueryClient();
  const { data: streamers = [], isLoading, isError } = useQuery({
    queryKey: ["streamers"],
    queryFn: () => api<Streamer[]>("/streamers"),
    refetchInterval: 10_000,
  });
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("douyin");
  const [rowUi, setRowUi] = useState<Record<number, RowUi>>({});
  const [editOpen, setEditOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<Streamer | null>(null);
  const [editName, setEditName] = useState("");
  const [editUrl, setEditUrl] = useState("");
  const [editPlatform, setEditPlatform] = useState("douyin");
  const [formError, setFormError] = useState<string | null>(null);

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
      setFormError(null);
    },
    onError: (e: Error) => setFormError(e.message || "添加失败"),
  });

  const importConfig = useMutation({
    mutationFn: () => api<Streamer[]>("/streamers/import-config", { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["streamers"] });
      setFormError(null);
    },
    onError: (e: Error) => setFormError(e.message || "恢复失败"),
  });

  const patch = useMutation({
    mutationFn: (body: { id: number; name: string; url: string; platform: string }) =>
      api<Streamer>(`/streamers/${body.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: body.name, url: body.url, platform: body.platform }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["streamers"] });
      setEditOpen(false);
      setEditTarget(null);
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

  function openEdit(s: Streamer) {
    setEditTarget(s);
    setEditName(s.name);
    setEditUrl(s.url);
    setEditPlatform(s.platform);
    setEditOpen(true);
  }

  async function onDeleteStreamer(s: Streamer) {
    if (
      !confirm(
        `删除主播「${s.name}」？\n将从后台列表移除，并同步从服务器 URL_config.ini 去掉该监测链接（录制进程会在下次读配置时生效）。`
      )
    )
      return;
    try {
      await api(`/streamers/${s.id}`, { method: "DELETE" });
      qc.invalidateQueries({ queryKey: ["streamers"] });
      setFormError(null);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "删除失败";
      setFormError(msg);
    }
  }

  function onAdd(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  function onSaveEdit(e: FormEvent) {
    e.preventDefault();
    if (!editTarget) return;
    patch.mutate({
      id: editTarget.id,
      name: editName.trim(),
      url: editUrl.trim(),
      platform: editPlatform,
    });
  }

  const statusExtra = (id: number) => rowUi[id];

  return (
    <div className="page-shell">
      <PageHeader
        title="直播监控"
        description="添加抖音或快手直播间后，录制进程按配置监测。开始、停止和删除都会写回现有接口。"
        actions={
          <Button type="button" variant="outline" className="min-h-11" disabled={importConfig.isPending} onClick={() => importConfig.mutate()}>
            {importConfig.isPending ? "恢复中…" : "从配置恢复"}
          </Button>
        }
      />
      {formError && (
        <p className="mb-3 text-sm text-red-600 break-all surface-card px-3 py-2" role="alert">
          {formError}
        </p>
      )}
      <Panel className="mb-4">
        <form onSubmit={onAdd} className="grid gap-2 md:grid-cols-[minmax(0,10rem)_minmax(0,1fr)_8rem_auto]">
          <input className="field" placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} required />
          <input className="field" placeholder="直播间 URL，快手可填短链或快手号" value={url} onChange={(e) => setUrl(e.target.value)} required />
          <select className="field" value={platform} onChange={(e) => setPlatform(e.target.value)}>
            <option value="douyin">抖音</option>
            <option value="kuaishou">快手</option>
          </select>
          <Button type="submit" className="min-h-11" disabled={create.isPending}>
            {create.isPending ? "添加中…" : "添加"}
          </Button>
        </form>
      </Panel>

      {isLoading && <p className="text-sm text-muted-foreground mb-3">加载中…</p>}
      {isError && <p className="text-sm text-red-600 mb-3">主播列表加载失败</p>}
      {!isLoading && streamers.length === 0 && <EmptyState title="还没有主播">在上方添加直播间，或从录制配置恢复。</EmptyState>}

      {streamers.length > 0 && <div className="hidden md:block overflow-x-auto surface-card">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="text-muted-foreground border-b border-border">
            <tr>
              <th className="text-left font-medium p-3">名称</th>
              <th className="text-left font-medium p-3">平台</th>
              <th className="text-left font-medium p-3">链接</th>
              <th className="text-left font-medium p-3">状态</th>
              <th className="p-3 text-right font-medium">操作</th>
            </tr>
          </thead>
          <tbody>
            {streamers.map((s) => {
              const ui = statusExtra(s.id);
              return (
                <tr key={s.id} className="border-t border-border">
                  <td className="p-2">{s.name}</td>
                  <td className="p-2">{platformLabel(s.platform)}</td>
                  <td className="p-2 max-w-[220px] truncate" title={s.url}>
                    {s.url || "—"}
                  </td>
                  <td className="p-2">
                    <div className="flex flex-wrap items-center gap-1">
                      <Badge tone={streamerStatusMeta(s.status).tone}>{streamerStatusMeta(s.status).label}</Badge>
                      {!s.enabled && <span className="text-muted-foreground text-xs">未监测</span>}
                    </div>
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
                  <td className="p-2">
                    <StreamerActions
                      s={s}
                      ui={ui}
                      onStart={onStart}
                      onStop={onStop}
                      onEdit={openEdit}
                      onDelete={onDeleteStreamer}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>}

      {streamers.length > 0 && <ul className="md:hidden space-y-3">
        {streamers.map((s) => {
          const ui = statusExtra(s.id);
          return (
            <li key={s.id} className="surface-card p-3">
              <div className="flex items-start justify-between gap-2">
                <p className="font-medium">{s.name}</p>
                <Badge tone={streamerStatusMeta(s.status).tone}>{streamerStatusMeta(s.status).label}</Badge>
              </div>
              <p className="text-xs text-muted-foreground break-all mt-1">{platformLabel(s.platform)}{!s.enabled ? " · 未监测" : ""}</p>
              <p className="text-xs mt-1 break-all text-muted-foreground">{s.url}</p>
              {ui?.label && (
                <p
                  className={`text-xs mt-1 ${ui.tone === "err" ? "text-red-500" : ui.tone === "ok" ? "text-green-600" : "text-muted-foreground"}`}
                >
                  {ui.label}
                </p>
              )}
              <div className="mt-2">
                <StreamerActions
                  s={s}
                  ui={ui}
                  onStart={onStart}
                  onStop={onStop}
                  onEdit={openEdit}
                  onDelete={onDeleteStreamer}
                />
              </div>
            </li>
          );
        })}
      </ul>}

      <Sheet
        open={editOpen}
        onClose={() => {
          setEditOpen(false);
          setEditTarget(null);
        }}
        side="bottom"
      >
        <h2 className="text-lg font-semibold mb-4">编辑主播</h2>
          <form onSubmit={onSaveEdit} className="space-y-3">
            <label className="block text-sm">
              名称
              <input
                className="field mt-1"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                required
              />
            </label>
            <label className="block text-sm">
              直播间 URL
              <input
                className="field mt-1"
                value={editUrl}
                onChange={(e) => setEditUrl(e.target.value)}
                required
              />
            </label>
            <label className="block text-sm">
              平台
              <select
                className="field mt-1"
                value={editPlatform}
                onChange={(e) => setEditPlatform(e.target.value)}
              >
                <option value="douyin">抖音</option>
                <option value="kuaishou">快手</option>
              </select>
            </label>
            <Button type="submit" className="w-full min-h-11" disabled={patch.isPending}>
              {patch.isPending ? "保存中…" : "保存"}
            </Button>
          </form>
      </Sheet>
    </div>
  );
}
