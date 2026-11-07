import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";

type Job = {
  id: number;
  file_id: number;
  status: string;
  retry_count: number;
  last_error: string | null;
};

export function UploadsPage() {
  const qc = useQueryClient();
  const { data: jobs = [] } = useQuery({
    queryKey: ["uploads"],
    queryFn: () => api<Job[]>("/uploads"),
    refetchInterval: 5000,
  });
  const retry = useMutation({
    mutationFn: (id: number) => api(`/uploads/${id}/retry`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["uploads"] }),
  });
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-4">上传队列</h1>
      <table className="w-full text-sm border border-border rounded-lg">
        <thead className="bg-muted">
          <tr>
            <th className="p-2 text-left">ID</th>
            <th className="p-2 text-left">文件</th>
            <th className="p-2 text-left">状态</th>
            <th className="p-2">重试</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((j) => (
            <tr key={j.id} className="border-t border-border">
              <td className="p-2">{j.id}</td>
              <td className="p-2">{j.file_id}</td>
              <td className="p-2">
                {j.status}
                {j.last_error && <span className="text-red-500 text-xs block">{j.last_error}</span>}
              </td>
              <td className="p-2 text-center">
                {j.status === "failed" && (
                  <Button type="button" variant="ghost" onClick={() => retry.mutate(j.id)}>
                    重试
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
