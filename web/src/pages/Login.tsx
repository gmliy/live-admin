import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken } from "../lib/api";
import { Button } from "../components/ui/button";

export function LoginPage() {
  const nav = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      const data = await api<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setToken(data.access_token);
      nav("/");
    } catch {
      setErr("登录失败");
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-background pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <form onSubmit={onSubmit} className="w-full max-w-sm surface-card p-8 space-y-4 shadow-md">
        <h1 className="text-xl font-semibold tracking-tight">Live Admin</h1>
        <p className="text-sm text-muted-foreground -mt-2">登录管理后台</p>
        <input
          className="w-full border border-border rounded-lg px-3 py-3 min-h-11 bg-background"
          placeholder="用户名"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <input
          className="w-full border border-border rounded-lg px-3 py-3 min-h-11 bg-background"
          type="password"
          placeholder="密码"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {err && <p className="text-sm text-red-500">{err}</p>}
        <Button type="submit" className="w-full">
          登录
        </Button>
      </form>
    </div>
  );
}
