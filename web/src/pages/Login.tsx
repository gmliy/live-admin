import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken } from "../lib/api";
import { Button } from "../components/ui/button";

export function LoginPage() {
  const nav = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [pending, setPending] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    setPending(true);
    try {
      const data = await api<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setToken(data.access_token);
      nav("/");
    } catch {
      setErr("用户名或密码不正确");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-background pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <form onSubmit={onSubmit} className="w-full max-w-sm surface-card p-6 sm:p-8 space-y-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Live Admin</h1>
          <p className="text-sm text-muted-foreground mt-1">登录直播录制管理后台</p>
        </div>
        <label className="block text-sm">
          用户名
          <input className="field mt-1" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </label>
        <label className="block text-sm">
          密码
          <input className="field mt-1" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
        <Button type="submit" className="w-full min-h-11" disabled={pending}>
          {pending ? "登录中…" : "登录"}
        </Button>
      </form>
    </div>
  );
}
