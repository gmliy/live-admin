import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";

export function SettingsPage() {
  const qc = useQueryClient();
  const { data: settings = {} } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Record<string, string>>("/settings"),
  });
  const { data: policies = [] } = useQuery({
    queryKey: ["policies"],
    queryFn: () => api<unknown[]>("/storage-policies"),
  });
  const [key, setKey] = useState("douyin_cookie");
  const [value, setValue] = useState("");
  const save = useMutation({
    mutationFn: () => api("/settings", { method: "PUT", body: JSON.stringify({ key, value }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setValue("");
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <div className="max-w-xl space-y-8">
      <h1 className="text-2xl font-semibold">设置</h1>
      <section>
        <h2 className="font-medium mb-2">密钥（加密存储，响应已脱敏）</h2>
        <form onSubmit={onSubmit} className="space-y-2">
          <select className="w-full border border-border rounded-md px-3 py-2" value={key} onChange={(e) => setKey(e.target.value)}>
            <option value="douyin_cookie">抖音 Cookie</option>
            <option value="kuaishou_cookie">快手 Cookie</option>
            <option value="r2_secret_access_key">R2 Secret</option>
          </select>
          <input
            className="w-full border border-border rounded-md px-3 py-2"
            placeholder="新值"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button type="submit">保存</Button>
        </form>
        <pre className="mt-4 text-xs bg-muted p-3 rounded-md">{JSON.stringify(settings, null, 2)}</pre>
      </section>
      <section>
        <h2 className="font-medium mb-2">存储策略</h2>
        <pre className="text-xs bg-muted p-3 rounded-md">{JSON.stringify(policies, null, 2)}</pre>
      </section>
    </div>
  );
}
