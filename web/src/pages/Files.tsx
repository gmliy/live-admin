import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";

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
  const [previewUrl, setPreviewUrl] = useState<Record<number, string>>({});
  const loadedPreview = useRef<Set<number>>(new Set());

  const { data: files = [], isLoading } = useQuery({
    queryKey: ["files"],
    queryFn: () => api<FileRow[]>("/files"),
  });

  const { data: scanner } = useQuery({
    queryKey: ["scanner-status"],
    queryFn: () => api<ScannerStatus>("/files/scanner-status"),
    refetchInterval: 30_000,
  });

  const rescan = useMutation({
    mutationFn: () => api<{ ingested: number }>("/files/rescan", { method: "POST" }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["files"] });
      qc.invalidateQueries({ queryKey: ["scanner-status"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
      setToast(`扫描完成，新增入库 ${d.ingested} 个文件`);
      window.setTimeout(() => setToast(null), 4000);
    },
    onError: () => setToast("扫描失败，请查看 worker 日志"),
  });

  const linkMutation = useMutation({
    mutationFn: (id: number) =>
      api<DownloadLink>(`/files/${id}/download-link`, {
        method: "POST",
        body: JSON.stringify({ ttl_hours: 24 }),
      }),
  });

  const delMut = useMutation({
    mutationFn: (id: number) => api(`/files/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["files"] }),
  });

  async function getLink(id: number): Promise<DownloadLink> {
    const data = await linkMutation.mutateAsync(id);
    setPreviewUrl((p) => ({ ...p, [id]: data.url }));
    return data;
  }

  async function onCopy(id: number) {
    const data = await getLink(id);
    const exp = new Date(data.expires_at).toLocaleString("zh-CN");
    try {
      await navigator.clipboard.writeText(data.url);
      setToast(`已复制下载链接，有效期至 ${exp}`);
    } catch {
      setToast(`复制失败，请手动复制：${data.url}`);
    }
    window.setTimeout(() => setToast(null), 6000);
  }

  const displayName = (f: FileRow) => f.display_name || f.path.split("/").pop() || f.path;

  return (
    <div className="max-w-full overflow-x-hidden">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between mb-4">
        <h1 className="text-xl md:text-2xl font-semibold">文件库</h1>
        <Button type="button" className="min-h-11" disabled={rescan.isPending} onClick={() => rescan.mutate()}>
          {rescan.isPending ? "扫描中…" : "立即扫描"}
        </Button>
      </div>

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

      {isLoading && <p className="text-muted-foreground">加载中…</p>}

      {!isLoading && files.length === 0 && (
        <div className="border border-dashed border-border rounded-lg p-6 text-sm text-muted-foreground space-y-2">
          <p className="font-medium text-foreground">暂无录制文件入库</p>
          <p>若宿主机已有 mp4：点击「立即扫描」或检查 worker 是否在运行。</p>
          <p>排查说明见仓库 docs/FILES_DEBUG.md。</p>
        </div>
      )}

      <ul className="space-y-3">
        {files.map((f) => (
          <li
            key={f.id}
            className="border border-border rounded-lg p-3 flex flex-col gap-3 md:flex-row md:items-start md:justify-between"
          >
            <div className="min-w-0 flex-1">
              <p className="font-medium truncate">{displayName(f)}</p>
              <p className="text-xs text-muted-foreground">
                {(f.size_bytes / 1024 / 1024).toFixed(2)} MB · {f.storage_location}
                {f.sealed ? " · 已封口" : ""}
              </p>
              {f.sealed && previewUrl[f.id] && (
                <video
                  className="mt-2 w-full max-w-md rounded border border-border"
                  controls
                  playsInline
                  preload="metadata"
                  src={previewUrl[f.id]}
                />
              )}
            </div>
            {f.sealed && (
              <div className="flex flex-wrap gap-2">
                <Button type="button" className="min-h-11" variant="ghost" onClick={() => getLink(f.id).then((d) => window.open(d.url, "_blank"))}>
                  下载
                </Button>
                <Button type="button" className="min-h-11" onClick={() => onCopy(f.id)}>
                  复制下载链接
                </Button>
                <Button
                  type="button"
                  className="min-h-11"
                  variant="ghost"
                  onClick={() => getLink(f.id).then(() => setToast("已加载预览"))}
                >
                  预览
                </Button>
                <Button
                  type="button"
                  className="min-h-11 text-red-600"
                  variant="ghost"
                  onClick={() => {
                    if (confirm("仅删除库中记录，不删磁盘文件。确定？")) delMut.mutate(f.id);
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
