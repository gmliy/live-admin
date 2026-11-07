import { useQuery } from "@tanstack/react-query";
import { api, getToken } from "../lib/api";
import { Button } from "../components/ui/button";

type FileRow = {
  id: number;
  path: string;
  size_bytes: number;
  storage_location: string;
  sealed: boolean;
};

export function FilesPage() {
  const { data: files = [] } = useQuery({
    queryKey: ["files"],
    queryFn: () => api<FileRow[]>("/files"),
  });
  const token = getToken();
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-4">文件库</h1>
      <ul className="space-y-2">
        {files.map((f) => (
          <li key={f.id} className="border border-border rounded-md p-3 flex flex-wrap items-center gap-3 justify-between">
            <div>
              <p className="font-medium truncate max-w-xl">{f.path.split("/").pop()}</p>
              <p className="text-xs text-muted-foreground">
                {(f.size_bytes / 1024).toFixed(1)} KB · {f.storage_location} {f.sealed ? "· 已封口" : ""}
              </p>
            </div>
            <div className="flex gap-2">
              {f.sealed && (
                <>
                  <video
                    className="w-48 rounded border border-border"
                    controls
                    src={token ? `/api/files/${f.id}/stream` : undefined}
                  />
                  <Button
                    type="button"
                    onClick={() => {
                      window.open(`/api/files/${f.id}/download`, "_blank");
                    }}
                  >
                    下载
                  </Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
