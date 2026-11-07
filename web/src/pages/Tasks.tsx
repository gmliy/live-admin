import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

export function TasksPage() {
  const { data: tasks = [] } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => api<unknown[]>("/tasks"),
    refetchInterval: 5000,
  });
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-4">实时任务</h1>
      <pre className="text-xs bg-muted p-4 rounded-lg overflow-auto max-h-[70vh]">{JSON.stringify(tasks, null, 2)}</pre>
    </div>
  );
}
