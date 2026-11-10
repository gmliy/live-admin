import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useState } from "react";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";
import { PageHeader, Panel } from "../components/ui/page";

type BrowserStatus = {
  active: boolean;
  platform: string | null;
  label: string;
  phase: string;
  message: string;
  login_ready: boolean;
  cookie_length: number;
  screenshot: string | null;
};

function CookieBrowser() {
  const qc = useQueryClient();
  const [clickText, setClickText] = useState("登录");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const { data } = useQuery({
    queryKey: ["cookie-browser"],
    queryFn: () => api<BrowserStatus>("/settings/cookie-browser"),
    refetchInterval: (q) => {
      const phase = q.state.data?.phase;
      if (phase === "opening" || phase === "waiting" || phase === "logged_in") return 2000;
      return false;
    },
  });

  const opening = data?.phase === "opening";
  const interactive = data?.phase === "waiting" || data?.phase === "logged_in";

  const start = useMutation({
    mutationFn: (body: { platform: string; url?: string }) =>
      api<BrowserStatus>("/settings/cookie-browser/start", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: (next) => {
      setError("");
      setNotice("");
      qc.setQueryData(["cookie-browser"], next);
    },
    onError: (err: Error) => setError(err.message),
  });

  const click = useMutation({
    mutationFn: () =>
      api<BrowserStatus>("/settings/cookie-browser/click", {
        method: "POST",
        body: JSON.stringify({ text: clickText || "登录" }),
      }),
    onSuccess: (next) => {
      setError("");
      qc.setQueryData(["cookie-browser"], next);
    },
    onError: (err: Error) => setError(err.message),
  });

  const reload = useMutation({
    mutationFn: () => api<BrowserStatus>("/settings/cookie-browser/reload", { method: "POST", body: "{}" }),
    onSuccess: (next) => {
      setError("");
      qc.setQueryData(["cookie-browser"], next);
    },
    onError: (err: Error) => setError(err.message),
  });

  const saveBrowser = useMutation({
    mutationFn: () =>
      api<{ message: string }>("/settings/cookie-browser/save", { method: "POST", body: "{}" }),
    onSuccess: (next) => {
      setError("");
      setNotice(next.message);
      qc.invalidateQueries({ queryKey: ["cookie-browser"] });
      qc.invalidateQueries({ queryKey: ["recorder-cookies"] });
      qc.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (err: Error) => setError(err.message),
  });

  const stop = useMutation({
    mutationFn: () => api<BrowserStatus>("/settings/cookie-browser/stop", { method: "POST", body: "{}" }),
    onSuccess: (next) => {
      setError("");
      qc.setQueryData(["cookie-browser"], next);
    },
    onError: (err: Error) => setError(err.message),
  });

  return (
    <Panel className="space-y-3">
      <h2 className="font-medium">浏览器登录获取 Cookie</h2>
      <p className="text-xs text-muted-foreground">
        扫码登录后保存。录制时直接向快手要直播地址，不用滑拼图，新加的快手主播也不用再验证。
      </p>
      <div className="grid grid-cols-2 gap-2">
        <Button type="button" className="min-h-11" disabled={start.isPending} onClick={() => start.mutate({ platform: "kuaishou" })}>
          {start.isPending ? "打开中…" : "打开快手登录"}
        </Button>
        <Button
          type="button"
          variant="outline"
          className="min-h-11"
          disabled={start.isPending}
          onClick={() => start.mutate({ platform: "douyin" })}
        >
          打开抖音登录
        </Button>
      </div>
      {data && (
        <p className="text-sm text-muted-foreground">
          {data.label ? `${data.label} · ` : ""}
          {data.message}
          {data.cookie_length > 0 ? ` · 已收集 ${data.cookie_length} 字符` : ""}
          {data.login_ready ? " · 已检测到登录" : ""}
        </p>
      )}
      {data?.screenshot && (
        <img
          src={`data:image/jpeg;base64,${data.screenshot}`}
          alt="服务器浏览器画面"
          className="w-full rounded-md border border-border bg-black"
        />
      )}
      {interactive && (
        <div className="space-y-2">
          <div className="flex gap-2">
            <input
              className="field flex-1"
              value={clickText}
              onChange={(e) => setClickText(e.target.value)}
              placeholder="要点击的文字，例如 登录"
            />
            <Button type="button" variant="outline" className="min-h-11" disabled={click.isPending} onClick={() => click.mutate()}>
              点击
            </Button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Button type="button" variant="ghost" className="min-h-11" disabled={reload.isPending} onClick={() => reload.mutate()}>
              刷新页面
            </Button>
            <Button
              type="button"
              className="min-h-11"
              disabled={!data?.login_ready || saveBrowser.isPending}
              onClick={() => saveBrowser.mutate()}
            >
              {saveBrowser.isPending ? "保存中…" : "保存并同步"}
            </Button>
          </div>
        </div>
      )}
      {(opening || interactive) && (
        <Button type="button" variant="danger" className="min-h-11 w-full" disabled={stop.isPending} onClick={() => stop.mutate()}>
          {opening ? "取消打开" : "关闭浏览器"}
        </Button>
      )}
      {notice && <p className="text-sm text-green-600 dark:text-green-400">{notice}</p>}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </Panel>
  );
}

type R2Status = {
  configured: boolean;
  endpoint_url: string;
  bucket_name: string;
  region: string;
  access_key_id: string;
  has_secret: boolean;
};

export function SettingsPage() {
  const qc = useQueryClient();
  useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Record<string, string>>("/settings"),
  });
  type PolicyRow = {
    id: number;
    name: string;
    location: string;
    disk_high_watermark_gb: number;
    disk_low_watermark_gb: number;
    is_default: boolean;
  };
  const { data: policies = [], refetch: refetchPolicies } = useQuery({
    queryKey: ["policies"],
    queryFn: () => api<PolicyRow[]>("/storage-policies"),
  });
  const defaultPolicy = policies.find((p) => p.is_default);
  const [policyLocation, setPolicyLocation] = useState("local");
  const [diskHigh, setDiskHigh] = useState("50");
  const [diskLow, setDiskLow] = useState("40");

  useEffect(() => {
    if (defaultPolicy) {
      setPolicyLocation(defaultPolicy.location);
      setDiskHigh(String(defaultPolicy.disk_high_watermark_gb));
      setDiskLow(String(defaultPolicy.disk_low_watermark_gb));
    }
  }, [defaultPolicy?.id, defaultPolicy?.location, defaultPolicy?.disk_high_watermark_gb, defaultPolicy?.disk_low_watermark_gb]);
  const { data: cookieState, refetch: refetchCookies } = useQuery({
    queryKey: ["recorder-cookies"],
    queryFn: () =>
      api<{
        douyin_configured: boolean;
        kuaishou_configured: boolean;
        kuaishou_login_ready?: boolean;
        douyin_length: number;
        kuaishou_length: number;
      }>("/settings/recorder-cookies"),
  });
  const { data: r2Status, refetch: refetchR2 } = useQuery({
    queryKey: ["r2-settings"],
    queryFn: () => api<R2Status>("/settings/r2"),
  });

  const [key, setKey] = useState("douyin_cookie");
  const [value, setValue] = useState("");
  const [r2Endpoint, setR2Endpoint] = useState("");
  const [r2KeyId, setR2KeyId] = useState("");
  const [r2Secret, setR2Secret] = useState("");
  const [r2Bucket, setR2Bucket] = useState("");
  const [r2Region, setR2Region] = useState("auto");

  const save = useMutation({
    mutationFn: () => api("/settings", { method: "PUT", body: JSON.stringify({ key, value }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      refetchCookies();
      setValue("");
    },
  });

  const saveR2 = useMutation({
    mutationFn: () =>
      api("/settings/r2", {
        method: "PUT",
        body: JSON.stringify({
          endpoint_url: r2Endpoint,
          access_key_id: r2KeyId,
          secret_access_key: r2Secret,
          bucket_name: r2Bucket,
          region: r2Region || "auto",
        }),
      }),
    onSuccess: () => {
      refetchR2();
      qc.invalidateQueries({ queryKey: ["settings"] });
      setR2Secret("");
    },
  });

  const savePolicy = useMutation({
    mutationFn: () =>
      api("/storage-policies/default", {
        method: "PATCH",
        body: JSON.stringify({
          location: policyLocation,
          disk_high_watermark_gb: parseFloat(diskHigh) || 50,
          disk_low_watermark_gb: parseFloat(diskLow) || 40,
        }),
      }),
    onSuccess: () => refetchPolicies(),
  });

  const ensurePolicy = useMutation({
    mutationFn: () => api("/storage-policies/ensure-default", { method: "POST", body: "{}" }),
    onSuccess: () => refetchPolicies(),
  });

  const syncCookies = useMutation({
    mutationFn: () => api("/settings/sync-recorder-cookies", { method: "POST", body: "{}" }),
    onSuccess: () => {
      refetchCookies();
      qc.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  function onR2Submit(e: FormEvent) {
    e.preventDefault();
    saveR2.mutate();
  }

  return (
    <div className="page-shell max-w-3xl space-y-4">
      <PageHeader title="设置" description="存储、平台登录和 Cookie。保存后仍走原来的接口，不会改录制进程本身。" />

      <Panel className="space-y-3">
        <h2 className="font-medium">Cloudflare R2</h2>
        <p className="text-xs text-muted-foreground">
          在 Cloudflare 控制台 → R2 → 桶 →「管理 R2 API 令牌」创建 S3 兼容密钥。Endpoint 形如
          https://&lt;account_id&gt;.r2.cloudflarestorage.com
        </p>
        {r2Status && (
          <p className="text-sm text-muted-foreground">
            状态：{r2Status.configured ? "已配置" : "未配置"}
            {r2Status.bucket_name ? ` · 桶 ${r2Status.bucket_name}` : ""}
          </p>
        )}
        <form onSubmit={onR2Submit} className="space-y-2 text-base">
          <input
            className="field"
            placeholder="Endpoint URL"
            value={r2Endpoint}
            onChange={(e) => setR2Endpoint(e.target.value)}
          />
          <input
            className="field"
            placeholder="Access Key ID"
            value={r2KeyId}
            onChange={(e) => setR2KeyId(e.target.value)}
          />
          <input
            className="field"
            placeholder="Secret Access Key"
            type="password"
            autoComplete="off"
            value={r2Secret}
            onChange={(e) => setR2Secret(e.target.value)}
          />
          <input
            className="field"
            placeholder="Bucket 名称"
            value={r2Bucket}
            onChange={(e) => setR2Bucket(e.target.value)}
          />
          <input
            className="field"
            placeholder="Region（一般 auto）"
            value={r2Region}
            onChange={(e) => setR2Region(e.target.value)}
          />
          <Button type="submit" className="min-h-11 w-full" disabled={saveR2.isPending}>
            {saveR2.isPending ? "保存中…" : "保存 R2 配置"}
          </Button>
        </form>
      </Panel>

      <CookieBrowser />

      <Panel>
        <h2 className="font-medium mb-2">手动粘贴 Cookie</h2>
        <form onSubmit={onSubmit} className="space-y-2">
          <select
            className="field"
            value={key}
            onChange={(e) => setKey(e.target.value)}
          >
            <option value="douyin_cookie">抖音 Cookie</option>
            <option value="kuaishou_cookie">快手 Cookie（须浏览器登录后整段复制）</option>
          </select>
          <textarea
            className="field-area"
            placeholder="粘贴完整 Cookie"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button type="submit" className="min-h-11 w-full">
            保存 Cookie
          </Button>
        </form>
        {cookieState && (
          <div className="text-sm mt-3 space-y-1">
            <p className="text-muted-foreground">
              抖音 {cookieState.douyin_configured ? `已配置 (${cookieState.douyin_length})` : "未配置"} · 快手{" "}
              {cookieState.kuaishou_configured ? `长度 ${cookieState.kuaishou_length}` : "未配置"}
            </p>
            {cookieState.kuaishou_configured && !cookieState.kuaishou_login_ready && (
              <p className="text-amber-600 dark:text-amber-400">
                当前快手 Cookie 仅为访客级，无法拉流。请用上方「打开快手登录」扫码，或在浏览器登录后粘贴整段 Cookie，再同步并重启录制进程。
              </p>
            )}
            {cookieState.kuaishou_login_ready && (
              <p className="text-green-600 dark:text-green-400">快手 Cookie 已登录。录制会直接取直播地址，不用再滑拼图。</p>
            )}
          </div>
        )}
        <Button
          type="button"
          variant="ghost"
          className="mt-2 min-h-11 w-full"
          disabled={syncCookies.isPending}
          onClick={() => syncCookies.mutate()}
        >
          同步到 DouyinLiveRecorder/config.ini
        </Button>
      </Panel>

      <Panel className="space-y-3">
        <h2 className="font-medium">存储策略</h2>
        <p className="text-xs text-muted-foreground">
          控制<strong>手动上传到 R2 之后</strong>本地文件如何处理。录制入库不会自动上传（请在文件库勾选后上传）。
        </p>
        {!defaultPolicy && (
          <div className="text-sm border border-dashed rounded-md p-3 space-y-2">
            <p>数据库里还没有默认策略，所以之前会显示 <code>[]</code>。</p>
            <Button type="button" className="min-h-11" disabled={ensurePolicy.isPending} onClick={() => ensurePolicy.mutate()}>
              初始化默认策略
            </Button>
          </div>
        )}
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            savePolicy.mutate();
          }}
        >
          <label className="block text-sm">
            上传完成后的存储
            <select
              className="field mt-1"
              value={policyLocation}
              onChange={(e) => setPolicyLocation(e.target.value)}
            >
              <option value="local">仅本地保留（上传到 R2 后仍保留本地副本，推荐）</option>
              <option value="both">本地 + R2 双份</option>
              <option value="r2">仅存 R2（上传成功后删除本地以省磁盘）</option>
            </select>
          </label>
          <label className="block text-sm">
            磁盘高水位 (GB)
            <input
              className="field mt-1"
              value={diskHigh}
              onChange={(e) => setDiskHigh(e.target.value)}
            />
          </label>
          <label className="block text-sm">
            磁盘低水位 (GB)
            <input
              className="field mt-1"
              value={diskLow}
              onChange={(e) => setDiskLow(e.target.value)}
            />
          </label>
          <Button type="submit" className="min-h-11 w-full" disabled={savePolicy.isPending}>
            {savePolicy.isPending ? "保存中…" : "保存存储策略"}
          </Button>
        </form>
      </Panel>
    </div>
  );
}
