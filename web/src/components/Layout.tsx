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
  ["/uploads", "上传到 R2"],
  ["/settings", "设置"],
] as const;

const bottomLinks = [
  ["/", "首页"],
  ["/streamers", "主播"],
  ["/files", "文件库"],
  ["/uploads", "上传"],
] as const;

export function Layout({ theme, onToggle }: { theme: "light" | "dark"; onToggle: () => void }) {
  useSSE();
  const [drawer, setDrawer] = useState(false);
  const [more, setMore] = useState(false);
  const nav = useNavigate();

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `rounded-lg px-3 py-2.5 text-sm min-h-10 flex items-center transition-colors ${
      isActive
        ? "bg-card text-foreground font-medium shadow-sm border border-border"
        : "text-muted-foreground hover:text-foreground hover:bg-card/60"
    }`;

  return (
    <div className="min-h-screen flex flex-col md:flex-row max-w-[100vw] overflow-x-hidden bg-background">
      <header className="md:hidden flex items-center justify-between border-b border-border/80 bg-card px-4 py-3 sticky top-0 z-40 pt-[max(0.75rem,env(safe-area-inset-top))]">
        <Link to="/" className="font-semibold tracking-tight">
          Live Admin
        </Link>
        <div className="flex gap-1">
          <Button type="button" variant="ghost" className="min-h-10 min-w-10" onClick={onToggle} aria-label="切换主题">
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </Button>
          <Button type="button" variant="ghost" className="min-h-10 min-w-10" onClick={() => setDrawer(true)} aria-label="菜单">
            <Menu size={20} />
          </Button>
        </div>
      </header>

      <aside className="hidden md:flex w-56 border-r border-border/80 bg-card/50 backdrop-blur-sm p-4 flex-col gap-1 shrink-0">
        <Link to="/" className="font-semibold text-lg tracking-tight mb-6 px-2">
          Live Admin
        </Link>
        {allLinks.map(([to, label]) => (
          <NavLink key={to} to={to} end={to === "/"} className={navClass}>
            {label}
          </NavLink>
        ))}
        <div className="mt-auto pt-4 flex gap-1 border-t border-border/60">
          <Button type="button" variant="ghost" className="flex-1" onClick={onToggle} aria-label="切换主题">
            {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
          </Button>
          <Button
            type="button"
            variant="ghost"
            className="flex-1"
            onClick={() => {
              setToken(null);
              window.location.href = "/login";
            }}
          >
            退出
          </Button>
        </div>
      </aside>

      <main className="flex-1 p-4 md:p-8 overflow-x-hidden pb-safe md:pb-8 max-w-full">
        <Outlet />
      </main>

      <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 border-t border-border/80 bg-card/95 backdrop-blur-md flex justify-around pb-[env(safe-area-inset-bottom)]">
        {bottomLinks.map(([to, label]) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex-1 text-center py-3 text-xs min-h-11 ${isActive ? "text-foreground font-medium" : "text-muted-foreground"}`
            }
          >
            {label}
          </NavLink>
        ))}
        <button
          type="button"
          className="flex-1 text-center py-3 text-xs min-h-11 text-muted-foreground"
          onClick={() => setMore(true)}
        >
          更多
        </button>
      </nav>

      <Sheet open={drawer} onClose={() => setDrawer(false)} side="left">
        <p className="font-semibold mb-4 tracking-tight">菜单</p>
        <div className="flex flex-col gap-1">
          {allLinks.map(([to, label]) => (
            <button
              key={to}
              type="button"
              className="text-left px-3 py-3 rounded-lg hover:bg-muted min-h-11 text-sm"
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
            className="text-left px-3 py-3 rounded-lg hover:bg-muted min-h-11 text-sm text-red-600"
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
          <Button type="button" variant="ghost" className="min-h-11 justify-start" onClick={() => { setMore(false); nav("/tasks"); }}>
            任务
          </Button>
          <Button type="button" variant="ghost" className="min-h-11 justify-start" onClick={() => { setMore(false); nav("/settings"); }}>
            设置
          </Button>
        </div>
      </Sheet>
    </div>
  );
}
