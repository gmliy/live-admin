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
    <div className="min-h-screen flex items-center justify-center p-4 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <form onSubmit={onSubmit} className="w-full max-w-sm border border-border rounded-lg p-6 bg-card space-y-4">
        <h1 className="text-xl font-semibold">Live Admin 登录</h1>
        <input
          className="w-full border border-border rounded-md px-3 py-3 min-h-11 bg-background"
          placeholder="用户名"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <input
          className="w-full border border-border rounded-md px-3 py-3 min-h-11 bg-background"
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
