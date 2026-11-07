import { Link, NavLink, Outlet } from "react-router-dom";
import { Moon, Sun } from "lucide-react";
import { Button } from "./ui/button";
import { useSSE } from "../hooks/useSSE";
import { setToken } from "../lib/api";

const links = [
  ["/", "仪表盘"],
  ["/streamers", "主播管理"],
  ["/tasks", "实时任务"],
  ["/files", "文件库"],
  ["/uploads", "上传队列"],
  ["/settings", "设置"],
] as const;

export function Layout({ theme, onToggle }: { theme: "light" | "dark"; onToggle: () => void }) {
  useSSE();
  return (
    <div className="min-h-screen flex">
      <aside className="w-56 border-r border-border bg-card p-4 flex flex-col gap-2">
        <Link to="/" className="font-semibold text-lg mb-4">
          Live Admin
        </Link>
        {links.map(([to, label]) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `rounded-md px-3 py-2 text-sm ${isActive ? "bg-muted font-medium" : "hover:bg-muted/60"}`
            }
          >
            {label}
          </NavLink>
        ))}
        <div className="mt-auto flex gap-2">
          <Button type="button" variant="ghost" onClick={onToggle} aria-label="Toggle theme">
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              setToken(null);
              window.location.href = "/login";
            }}
          >
            退出
          </Button>
        </div>
      </aside>
      <main className="flex-1 p-6 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
