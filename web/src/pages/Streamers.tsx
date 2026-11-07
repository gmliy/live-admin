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

export function StreamersPage() {
  const qc = useQueryClient();
  const { data: streamers = [] } = useQuery({
    queryKey: ["streamers"],
    queryFn: () => api<Streamer[]>("/streamers"),
  });
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("douyin");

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

  async function toggleStart(s: Streamer) {
    await api(`/streamers/${s.id}/${s.status === "recording" ? "stop" : "start"}`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["streamers"] });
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
          {streamers.map((s) => (
            <tr key={s.id} className="border-t border-border">
              <td className="p-2">{s.name}</td>
              <td className="p-2">{s.platform}</td>
              <td className="p-2">{s.status}</td>
              <td className="p-2 text-center">
                <Button type="button" variant="ghost" onClick={() => toggleStart(s)}>
                  {s.status === "recording" ? "停止" : "开始"}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
