import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { absoluteMediaUrl, copyTextToClipboardAsync, playbackUrlFromLink, triggerBrowserDownload } from "../lib/download";
import { Button } from "../components/ui/button";
import { PageHeader } from "../components/ui/page";
import { formatBytes, storageLocationLabel } from "../lib/storageLocation";

type FileRow = {
  id: number;
  display_name?: string;
  path: string;
  size_bytes: number;
  storage_location: string;
  sealed: boolean;
  is_mp4?: boolean;
  created_at?: string;
};

type DownloadLink = {
  url: string;
  playback_url?: string;
  playback_fallback_url?: string | null;
  expires_at: string;
  source?: "local" | "r2";
};
type ScannerStatus = {
  scanner_last_run: string | null;
  scanner_last_error: string | null;
  recordings_dir: string;
  recordings_dir_file_count: number;
  recordings_in_progress_count?: number;
};

export function FilesPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<string | null>(null);
  const [copySheetUrl, setCopySheetUrl] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<Record<number, string>>({});
  const [activePreviewId, setActivePreviewId] = useState<number | null>(null);
  const [previewLoadingId, setPreviewLoadingId] = useState<number | null>(null);
  const [previewExternalUrl, setPreviewExternalUrl] = useState<string | null>(null);
  const [previewPlayError, setPreviewPlayError] = useState<string | null>(null);
  const [previewSource, setPreviewSource] = useState<Record<number, "local" | "r2">>({});
  const [previewMode, setPreviewMode] = useState<Record<number, "local" | "r2">>({});
  const [previewFallbackUrl, setPreviewFallbackUrl] = useState<Record<number, string>>({});
  const [previewTriedFallback, setPreviewTriedFallback] = useState<Record<number, boolean>>({});
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const previewVideoRef = useRef<HTMLVideoElement | null>(null);
  const copyInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (copySheetUrl && copyInputRef.current) {
      copyInputRef.current.focus();
      copyInputRef.current.select();
    }
  }, [copySheetUrl]);

  const { data: files = [], isLoading } = useQuery({
    queryKey: ["files"],
    queryFn: () => api<FileRow[]>("/files"),
  });

  const { data: scanner } = useQuery({
    queryKey: ["scanner-status"],
    queryFn: () => api<ScannerStatus>("/files/scanner-status"),
    refetchInterval: 30_000,
  });

  const sealedIds = files.filter((f) => f.sealed).map((f) => f.id);
  const allSealedSelected = sealedIds.length > 0 && sealedIds.every((id) => selected.has(id));

  const rescan = useMutation({
    mutationFn: () => api<{ ingested: number }>("/files/rescan", { method: "POST" }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["files"] });
      qc.invalidateQueries({ queryKey: ["scanner-status"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
      setToast(`扫描完成，新增入库 ${d.ingested} 个文件`);
      window.setTimeout(() => setToast(null), 4000);
    },
    onError: () => setToast("扫描失败，请查看上传服务日志"),
  });

  const uploadR2 = useMutation({
    mutationFn: (file_ids: number[]) =>
      api<{ queued: number; job_ids: number[]; skipped: number[] }>("/files/enqueue-upload", {
        method: "POST",
        body: JSON.stringify({ file_ids }),
      }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["uploads"] });
      qc.invalidateQueries({ queryKey: ["files"] });
      setSelected(new Set());
      const msg =
        d.queued > 0
          ? `已加入上传队列 ${d.queued} 个，正在上传；若失败请到「上传」页看原因（常见：R2 未在设置里配置）`
          : d.skipped.length
            ? "未加入队列（可能已在云端或文件未封口）"
            : "未选择有效文件";
      setToast(msg);
      window.setTimeout(() => setToast(null), 8000);
    },
    onError: () => setToast("加入上传队列失败，请确认 R2 已在设置中配置"),
  });

  const delMut = useMutation({
    mutationFn: (id: number) =>
      api<{ ok: boolean; disk_deleted?: boolean; warning?: string }>(`/files/${id}`, { method: "DELETE" }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["files"] });
      if (d.disk_deleted) setToast("已删除库记录及本地文件");
      else if (d.warning) setToast(`已删除库记录；${d.warning}`);
      else setToast("已删除库记录");
      window.setTimeout(() => setToast(null), 5000);
    },
    onError: (e: Error) => {
      setToast(e.message.includes("upload") ? "删除失败：请先重试（已修复上传任务冲突）" : `删除失败：${e.message}`);
      window.setTimeout(() => setToast(null), 5000);
    },
  });

  async function signedUrl(
    id: number,
    inline = false,
    opts?: { source?: "auto" | "local" | "r2" },
  ): Promise<{ playback: string; absolute: string; expires_at: string; source?: "local" | "r2" }> {
    const data = await api<DownloadLink>(`/files/${id}/download-link`, {
      method: "POST",
      body: JSON.stringify({
        ttl_hours: 24,
        inline: Boolean(inline),
        source: opts?.source ?? "auto",
      }),
    });
    const playback = playbackUrlFromLink(data, inline);
    return {
      playback,
      absolute: absoluteMediaUrl(data.playback_url || data.url),
      expires_at: data.expires_at,
      source: data.source,
    };
  }

  useEffect(() => {
    const el = previewVideoRef.current;
    const src = activePreviewId != null ? previewUrl[activePreviewId] : undefined;
    if (!el || !src) return;
    el.load();
  }, [activePreviewId, previewUrl]);

  function onPreviewVideoError(id: number) {
    const el = previewVideoRef.current;
    if (!el || activePreviewId !== id) return;
    const fallback = previewFallbackUrl[id];
    if (fallback && !previewTriedFallback[id]) {
      setPreviewTriedFallback((p) => ({ ...p, [id]: true }));
      setPreviewUrl((p) => ({ ...p, [id]: fallback }));
      setPreviewPlayError("直连失败，已改用经服务器的备用线路（较慢）…");
      setToast("R2 直连失败，正在尝试备用播放线路");
      window.setTimeout(() => setToast(null), 4000);
      return;
    }
    window.setTimeout(() => {
      const cur = previewVideoRef.current;
      if (!cur || activePreviewId !== id) return;
      if (cur.readyState >= 2 && Number.isFinite(cur.duration) && cur.duration > 0) {
        setPreviewPlayError(null);
        return;
      }
      if (cur.error) {
        setPreviewPlayError(
          "内嵌播放失败：本机出口慢时请选「R2 播放」并等待缓冲，或用「新窗口播放」/下载后用 VLC",
        );
      }
    }, 3500);
  }

  async function onDownload(f: FileRow) {
    try {
      const { absolute } = await signedUrl(f.id, false);
      triggerBrowserDownload(absolute, displayName(f));
    } catch {
      setToast("获取下载链接失败");
      window.setTimeout(() => setToast(null), 4000);
    }
  }

  async function onCopy(id: number) {
    try {
      const { absolute, expires_at } = await signedUrl(id, false);
      const expText = new Date(expires_at).toLocaleString("zh-CN");
      const ok = await copyTextToClipboardAsync(absolute);
      if (ok) {
        setToast(`已复制下载链接，有效期至 ${expText}`);
        window.setTimeout(() => setToast(null), 4000);
      } else {
        setCopySheetUrl(absolute);
        setToast("无法自动写入剪贴板，请在下方长按链接全选复制");
      }
    } catch {
      setToast("获取下载链接失败");
      window.setTimeout(() => setToast(null), 4000);
    }
  }

  async function loadPreview(id: number, source: "local" | "r2") {
    setPreviewLoadingId(id);
    setPreviewPlayError(null);
    try {
      const data = await api<DownloadLink>(`/files/${id}/download-link`, {
        method: "POST",
        body: JSON.stringify({ ttl_hours: 24, inline: true, source }),
      });
      const playback = playbackUrlFromLink(data, true);
      const absolute = absoluteMediaUrl(data.playback_url || data.url);
      setPreviewUrl((p) => ({ ...p, [id]: playback }));
      if (data.playback_fallback_url) {
        setPreviewFallbackUrl((p) => ({ ...p, [id]: data.playback_fallback_url! }));
      } else {
        setPreviewFallbackUrl((p) => {
          const next = { ...p };
          delete next[id];
          return next;
        });
      }
      setPreviewTriedFallback((p) => ({ ...p, [id]: false }));
      setPreviewExternalUrl(absolute);
      setPreviewSource((p) => ({ ...p, [id]: data.source ?? source }));
      setPreviewMode((p) => ({ ...p, [id]: source }));
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "预览失败";
      setPreviewPlayError(msg);
      setToast(msg);
      window.setTimeout(() => setToast(null), 5000);
    } finally {
      setPreviewLoadingId((cur) => (cur === id ? null : cur));
    }
  }

  function onPreview(id: number) {
    if (activePreviewId === id) {
      setActivePreviewId(null);
      setPreviewExternalUrl(null);
      return;
    }
    const row = files.find((f) => f.id === id);
    const initial: "local" | "r2" = row?.storage_location === "r2" ? "r2" : "local";
    setActivePreviewId(id);
    setPreviewMode((p) => ({ ...p, [id]: initial }));
    void loadPreview(id, initial);
  }

  function toggleSelect(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleSelectAll() {
    if (allSealedSelected) setSelected(new Set());
    else setSelected(new Set(sealedIds));
  }

  const displayName = (f: FileRow) => f.display_name || f.path.split("/").pop() || f.path;

  return (
    <div className="page-shell overflow-x-hidden">
      <PageHeader
        title="文件库"
        description="录制完成后只入库到本地。勾选已封口文件再上传到 R2。大文件预览会持续拉流，网速不够时请先下载。"
        actions={
          <>
            <Button type="button" className="min-h-11" disabled={uploadR2.isPending || selected.size === 0} onClick={() => uploadR2.mutate([...selected])}>
              {uploadR2.isPending ? "提交中…" : `上传到 R2 (${selected.size})`}
            </Button>
            <Button type="button" variant="outline" className="min-h-11" disabled={rescan.isPending} onClick={() => rescan.mutate()}>
              {rescan.isPending ? "扫描中…" : "立即扫描"}
            </Button>
          </>
        }
      />

      <p className="text-xs text-muted-foreground mb-3">
        录制完成后仅入库到本地，不会自动上传。勾选文件后点「上传到 R2」，在「上传」页查看进度与是否成功。
        内嵌预览会按网速持续拉流，单段几百 MB 的竖屏录制通常需要稳定数 Mbps，慢网会缓冲或卡顿，可先下载到本地播放，或上传 R2 后用公网 CDN 链接观看。
      </p>

      {scanner && (
        <p className="text-xs text-muted-foreground mb-3 break-all">
          扫描目录：{scanner.recordings_dir} · 已完成 {scanner.recordings_dir_file_count} 个 · 正在录制{" "}
          {scanner.recordings_in_progress_count ?? 0} 个（未写入文件库） · 最近扫描{" "}
          {scanner.scanner_last_run ? new Date(scanner.scanner_last_run).toLocaleString("zh-CN") : "尚无"}
          {scanner.scanner_last_error && (
            <span className="text-red-500 block">最近错误：{scanner.scanner_last_error}</span>
          )}
        </p>
      )}

      {toast && (
        <p className="mb-3 text-sm bg-muted border border-border rounded-md px-3 py-2 break-all" role="status">
          {toast}
        </p>
      )}

      {copySheetUrl && (
        <div className="mb-3 border border-border rounded-lg p-3 space-y-2 bg-card">
          <p className="text-sm font-medium">手动复制下载链接</p>
          <input
            ref={copyInputRef}
            className="w-full text-base border border-border rounded-md px-3 py-2 min-h-11"
            readOnly
            value={copySheetUrl}
            onFocus={(e) => e.target.select()}
          />
          <div className="flex gap-2">
            <Button
              type="button"
              className="min-h-11"
              onClick={async () => {
                const ok = await copyTextToClipboardAsync(copySheetUrl);
                setToast(ok ? "已复制" : "仍无法自动复制，请用手指长按输入框全选");
              }}
            >
              再试复制
            </Button>
            <Button type="button" variant="ghost" className="min-h-11" onClick={() => setCopySheetUrl(null)}>
              关闭
            </Button>
          </div>
        </div>
      )}

      {isLoading && <p className="text-muted-foreground">加载中…</p>}

      {!isLoading && files.length === 0 && (
        <div className="surface-card p-6 text-sm text-muted-foreground space-y-2">
          <p className="font-medium text-foreground">暂无录制文件入库</p>
          <p>若宿主机已有 mp4：点击「立即扫描」或检查后台上传服务是否在运行。</p>
          <p>排查说明见仓库 docs/FILES_DEBUG.md。</p>
        </div>
      )}

      {!isLoading && files.length > 0 && (
        <label className="flex items-center gap-2 text-sm mb-2 min-h-11 cursor-pointer">
          <input
            type="checkbox"
            className="w-4 h-4"
            checked={allSealedSelected}
            onChange={toggleSelectAll}
          />
          全选已封口文件
        </label>
      )}

      <ul className="space-y-3">
        {files.map((f) => (
          <li
            key={f.id}
            className="surface-card p-3 flex flex-col gap-3 md:flex-row md:items-start md:justify-between"
          >
            <div className="flex gap-3 min-w-0 flex-1">
              {f.sealed && (
                <input
                  type="checkbox"
                  className="w-4 h-4 mt-1 shrink-0"
                  checked={selected.has(f.id)}
                  onChange={() => toggleSelect(f.id)}
                  aria-label={`选择 ${displayName(f)}`}
                />
              )}
              <div className="min-w-0 flex-1">
                <p className="font-medium truncate">{displayName(f)}</p>
                <p className="text-xs text-muted-foreground">
                  {formatBytes(f.size_bytes)} · {storageLocationLabel(f.storage_location)}
                  {f.created_at ? ` · ${new Date(f.created_at).toLocaleString("zh-CN")}` : ""}
                  {f.path.toLowerCase().endsWith(".mp4") ? " · MP4" : ""}
                  {f.sealed ? " · 已封口" : ""}
                </p>
                {f.sealed && activePreviewId === f.id && (
                  <>
                    {previewLoadingId === f.id && (
                      <p className="mt-2 text-sm text-muted-foreground">
                        {previewUrl[f.id]
                          ? "正在缓冲视频（大文件约 600MB 时请等待 10–30 秒再点播放）…"
                          : "正在获取播放地址…"}
                      </p>
                    )}
                    {previewUrl[f.id] && (
                      <div className="mt-2 space-y-2 max-w-md">
                        {(f.storage_location === "both" || f.storage_location === "r2") && (
                          <div className="flex flex-wrap gap-2 items-center">
                            {f.storage_location === "both" && (
                              <>
                                <Button
                                  type="button"
                                  variant={previewMode[f.id] === "local" ? "default" : "outline"}
                                  className="min-h-9"
                                  disabled={previewLoadingId === f.id}
                                  onClick={() => void loadPreview(f.id, "local")}
                                >
                                  本机播放
                                </Button>
                                <Button
                                  type="button"
                                  variant={previewMode[f.id] === "r2" ? "default" : "outline"}
                                  className="min-h-9"
                                  disabled={previewLoadingId === f.id}
                                  onClick={() => void loadPreview(f.id, "r2")}
                                >
                                  R2 播放
                                </Button>
                              </>
                            )}
                            {f.storage_location === "r2" && (
                              <span className="text-xs text-muted-foreground">仅云端 · Cloudflare R2</span>
                            )}
                            {previewSource[f.id] === "r2" && f.storage_location === "both" && (
                              <span className="text-xs text-muted-foreground">
                                当前：R2（优先直连 Cloudflare，不经 VPS 出口）
                              </span>
                            )}
                            {previewSource[f.id] === "local" && f.storage_location === "both" && (
                              <span className="text-xs text-muted-foreground">当前：本机线路</span>
                            )}
                          </div>
                        )}
                        <video
                          ref={activePreviewId === f.id ? previewVideoRef : undefined}
                          key={previewUrl[f.id]}
                          className="w-full rounded border border-border bg-black"
                          controls
                          playsInline
                          preload="metadata"
                          src={previewUrl[f.id]}
                          onLoadedMetadata={() => {
                            if (activePreviewId === f.id) setPreviewPlayError(null);
                          }}
                          onError={() => onPreviewVideoError(f.id)}
                        />
                        {activePreviewId === f.id && previewPlayError && (
                          <p className="text-xs text-amber-700 dark:text-amber-400">{previewPlayError}</p>
                        )}
                        {activePreviewId === f.id && previewExternalUrl && (
                          <a
                            className="text-sm text-primary underline"
                            href={previewExternalUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            新窗口播放
                          </a>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
            {f.sealed && (
              <div className="flex flex-wrap gap-2">
                <Button type="button" className="min-h-11" variant="ghost" onClick={() => onDownload(f)}>
                  下载
                </Button>
                <Button type="button" className="min-h-11" onClick={() => onCopy(f.id)}>
                  复制下载链接
                </Button>
                <Button type="button" className="min-h-11" variant="ghost" onClick={() => onPreview(f.id)}>
                  {activePreviewId === f.id ? "关闭预览" : "预览"}
                </Button>
                <Button
                  type="button"
                  className="min-h-11 text-red-600"
                  variant="ghost"
                  onClick={() => {
                    if (confirm("将删除数据库记录并删除本地录制文件，确定？")) delMut.mutate(f.id);
                  }}
                >
                  删除记录
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
