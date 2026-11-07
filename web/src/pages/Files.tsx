import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { copyTextToClipboardAsync, sameOriginSignedUrl, triggerBrowserDownload } from "../lib/download";
import { Button } from "../components/ui/button";
import { storageLocationLabel } from "../lib/storageLocation";

type FileRow = {
  id: number;
  display_name?: string;
  path: string;
  size_bytes: number;
  storage_location: string;
  sealed: boolean;
};

type DownloadLink = { url: string; expires_at: string };
type ScannerStatus = {
  scanner_last_run: string | null;
  scanner_last_error: string | null;
  recordings_dir: string;
  recordings_dir_file_count: number;
};

export function FilesPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<string | null>(null);
  const [copySheetUrl, setCopySheetUrl] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<Record<number, string>>({});
  const [activePreviewId, setActivePreviewId] = useState<number | null>(null);
  const [previewLoadingId, setPreviewLoadingId] = useState<number | null>(null);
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
      setSelected(new Set());
      const msg =
        d.queued > 0
          ? `已加入上传队列 ${d.queued} 个，请到「上传」页查看进度`
          : d.skipped.length
            ? "未加入队列（可能已在云端或文件未封口）"
            : "未选择有效文件";
      setToast(msg);
      window.setTimeout(() => setToast(null), 6000);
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

  async function signedUrl(id: number, inline = false): Promise<{ url: string; expires_at: string }> {
    const data = await api<DownloadLink>(`/files/${id}/download-link`, {
      method: "POST",
      body: JSON.stringify({ ttl_hours: 24, inline: Boolean(inline) }),
    });
    return { url: sameOriginSignedUrl(data.url), expires_at: data.expires_at };
  }

  useEffect(() => {
    const el = previewVideoRef.current;
    if (!el || activePreviewId == null || !previewUrl[activePreviewId]) return;
    el.load();
  }, [activePreviewId, previewUrl]);

  async function onDownload(f: FileRow) {
    try {
      const { url } = await signedUrl(f.id, false);
      triggerBrowserDownload(url, displayName(f));
    } catch {
      setToast("获取下载链接失败");
      window.setTimeout(() => setToast(null), 4000);
    }
  }

  async function onCopy(id: number) {
    try {
      const { url, expires_at } = await signedUrl(id, false);
      const expText = new Date(expires_at).toLocaleString("zh-CN");
      const ok = await copyTextToClipboardAsync(url);
      if (ok) {
        setToast(`已复制下载链接，有效期至 ${expText}`);
        window.setTimeout(() => setToast(null), 4000);
      } else {
        setCopySheetUrl(url);
        setToast("无法自动写入剪贴板，请在下方长按链接全选复制");
      }
    } catch {
      setToast("获取下载链接失败");
      window.setTimeout(() => setToast(null), 4000);
    }
  }

  async function onPreview(id: number) {
    if (activePreviewId === id) {
      setActivePreviewId(null);
      return;
    }
    setActivePreviewId(id);
    if (previewUrl[id]) return;
    setPreviewLoadingId(id);
    try {
      const { url } = await signedUrl(id, true);
      setPreviewUrl((p) => ({ ...p, [id]: url }));
    } catch {
      setActivePreviewId(null);
      setToast("预览失败，请检查文件是否存在");
      window.setTimeout(() => setToast(null), 4000);
    } finally {
      setPreviewLoadingId((cur) => (cur === id ? null : cur));
    }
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
    <div className="max-w-full overflow-x-hidden">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between mb-4">
        <h1 className="text-xl md:text-2xl font-semibold">文件库</h1>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            className="min-h-11"
            disabled={uploadR2.isPending || selected.size === 0}
            onClick={() => uploadR2.mutate([...selected])}
          >
            {uploadR2.isPending ? "提交中…" : `上传到 R2 (${selected.size})`}
          </Button>
          <Button type="button" className="min-h-11" disabled={rescan.isPending} onClick={() => rescan.mutate()}>
            {rescan.isPending ? "扫描中…" : "立即扫描"}
          </Button>
        </div>
      </div>

      <p className="text-xs text-muted-foreground mb-3">
        录制完成后仅入库到本地，不会自动上传。勾选文件后点「上传到 R2」，在「上传」页查看进度与是否成功。
      </p>

      {scanner && (
        <p className="text-xs text-muted-foreground mb-3 break-all">
          扫描目录：{scanner.recordings_dir} · 磁盘媒体文件 {scanner.recordings_dir_file_count} 个 · 最近扫描{" "}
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
        <div className="border border-dashed border-border rounded-lg p-6 text-sm text-muted-foreground space-y-2">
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
            className="border border-border rounded-lg p-3 flex flex-col gap-3 md:flex-row md:items-start md:justify-between"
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
                  {(f.size_bytes / 1024 / 1024).toFixed(2)} MB · {storageLocationLabel(f.storage_location)}
                  {f.sealed ? " · 已封口" : ""}
                </p>
                {f.sealed && activePreviewId === f.id && (
                  <>
                    {previewLoadingId === f.id && !previewUrl[f.id] && (
                      <p className="mt-2 text-sm text-muted-foreground">正在加载预览…</p>
                    )}
                    {previewUrl[f.id] && (
                      <video
                        ref={activePreviewId === f.id ? previewVideoRef : undefined}
                        key={previewUrl[f.id]}
                        className="mt-2 w-full max-w-md rounded border border-border"
                        controls
                        playsInline
                        preload="auto"
                        src={previewUrl[f.id]}
                      />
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
