import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Menu, Moon, Sun } from "lucide-react";
import { Button } from "./ui/button";
import { Sheet } from "./ui/sheet";
import { useSSE } from "../hooks/useSSE";
import { setToken } from "../lib/api";

const allLinks = [
  ["/", "仪表盘"],
  ["/streamers", "主播"],
  ["/tasks", "任务"],
  ["/files", "文件库"],
  ["/uploads", "上传"],
  ["/settings", "设置"],
] as const;

const bottomLinks = [
  ["/", "仪表盘"],
  ["/streamers", "主播"],
  ["/tasks", "任务"],
  ["/files", "文件库"],
] as const;

export function Layout({ theme, onToggle }: { theme: "light" | "dark"; onToggle: () => void }) {
  useSSE();
  const [drawer, setDrawer] = useState(false);
  const [more, setMore] = useState(false);
  const nav = useNavigate();

  return (
    <div className="min-h-screen flex flex-col md:flex-row max-w-[100vw] overflow-x-hidden">
      <header className="md:hidden flex items-center justify-between border-b border-border bg-card px-3 py-2 sticky top-0 z-40 pt-[max(0.5rem,env(safe-area-inset-top))]">
        <Link to="/" className="font-semibold">
          Live Admin
        </Link>
        <div className="flex gap-1">
          <Button type="button" variant="ghost" className="min-h-11 min-w-11" onClick={onToggle} aria-label="主题">
            {theme === "dark" ? <Sun size={20} /> : <Moon size={20} />}
          </Button>
          <Button type="button" variant="ghost" className="min-h-11 min-w-11" onClick={() => setDrawer(true)} aria-label="菜单">
            <Menu size={22} />
          </Button>
        </div>
      </header>

      <aside className="hidden md:flex w-56 border-r border-border bg-card p-4 flex-col gap-2 shrink-0">
        <Link to="/" className="font-semibold text-lg mb-4">
          Live Admin
        </Link>
        {allLinks.map(([to, label]) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `rounded-md px-3 py-2 text-sm min-h-11 flex items-center ${isActive ? "bg-muted font-medium" : "hover:bg-muted/60"}`
            }
          >
            {label}
          </NavLink>
        ))}
        <div className="mt-auto flex gap-2">
          <Button type="button" variant="ghost" onClick={onToggle} aria-label="主题">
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

      <main className="flex-1 p-4 md:p-6 overflow-x-hidden pb-safe md:pb-6 max-w-full">
        <Outlet />
      </main>

      <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 border-t border-border bg-card flex justify-around pb-[env(safe-area-inset-bottom)]">
        {bottomLinks.map(([to, label]) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex-1 text-center py-3 text-xs min-h-11 ${isActive ? "text-primary font-medium" : "text-muted-foreground"}`
            }
          >
            {label}
          </NavLink>
        ))}
        <button type="button" className="flex-1 text-center py-3 text-xs min-h-11 text-muted-foreground" onClick={() => setMore(true)}>
          更多
        </button>
      </nav>

      <Sheet open={drawer} onClose={() => setDrawer(false)} side="left">
        <p className="font-semibold mb-3">菜单</p>
        <div className="flex flex-col gap-1">
          {allLinks.map(([to, label]) => (
            <button
              key={to}
              type="button"
              className="text-left px-3 py-3 rounded-md hover:bg-muted min-h-11"
              onClick={() => {
                setDrawer(false);
                nav(to);
              }}
            >
              {label}
            </button>
          ))}
          <button
            type="button"
            className="text-left px-3 py-3 rounded-md hover:bg-muted min-h-11 text-red-500"
            onClick={() => {
              setToken(null);
              window.location.href = "/login";
            }}
          >
            退出登录
          </button>
        </div>
      </Sheet>

      <Sheet open={more} onClose={() => setMore(false)} side="bottom">
        <p className="font-semibold mb-3">更多</p>
        <div className="flex flex-col gap-2">
          <Button type="button" variant="ghost" className="min-h-11 justify-start" onClick={() => { setMore(false); nav("/uploads"); }}>
            上传队列
          </Button>
          <Button type="button" variant="ghost" className="min-h-11 justify-start" onClick={() => { setMore(false); nav("/settings"); }}>
            设置
          </Button>
        </div>
      </Sheet>
    </div>
  );
}
