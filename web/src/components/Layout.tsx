import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  CloudUpload,
  Clapperboard,
  FolderOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PanelLeft,
  Radio,
  Settings,
  Sun,
} from "lucide-react";
import { Button, IconButton } from "./ui/button";
import { Sheet } from "./ui/sheet";
import { useSSE } from "../hooks/useSSE";
import { api, setToken } from "../lib/api";

const NAV = [
  { to: "/", label: "总览", icon: LayoutDashboard, end: true },
  { to: "/streamers", label: "直播监控", icon: Radio, end: false },
  { to: "/tasks", label: "录制任务", icon: Clapperboard, end: false },
  { to: "/files", label: "文件库", icon: FolderOpen, end: false },
  { to: "/uploads", label: "上传", icon: CloudUpload, end: false },
  { to: "/settings", label: "设置", icon: Settings, end: false },
] as const;

function logout() {
  setToken(null);
  window.location.href = "/login";
}

export function Layout({ theme, onToggle }: { theme: "light" | "dark"; onToggle: () => void }) {
  useSSE();
  const loc = useLocation();
  const nav = useNavigate();
  const [drawer, setDrawer] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("nav-collapsed") === "1");
  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => api<{ id: number; username: string }>("/auth/me"),
  });
  const current = NAV.find((item) => (item.end ? loc.pathname === item.to : loc.pathname.startsWith(item.to)));

  useEffect(() => {
    localStorage.setItem("nav-collapsed", collapsed ? "1" : "0");
  }, [collapsed]);

  useEffect(() => {
    setDrawer(false);
    setAccountOpen(false);
  }, [loc.pathname]);

  const itemClass = (active: boolean, compact: boolean) =>
    `flex items-center gap-3 rounded-lg text-sm min-h-10 transition-colors ${
      compact ? "justify-center px-0" : "px-3"
    } ${active ? "bg-primary/10 text-primary font-medium" : "text-muted-foreground hover:bg-muted hover:text-foreground"}`;

  function NavItems({ compact, onPick }: { compact: boolean; onPick?: () => void }) {
    return (
      <>
        {NAV.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={item.label}
              onClick={onPick}
              className={({ isActive }) => itemClass(isActive, compact)}
            >
              <Icon size={18} strokeWidth={1.75} />
              {!compact && <span>{item.label}</span>}
            </NavLink>
          );
        })}
      </>
    );
  }

  return (
    <div className="min-h-screen flex max-w-[100vw] overflow-x-hidden bg-background">
      <aside
        className={`hidden lg:flex shrink-0 flex-col border-r border-border bg-card ${collapsed ? "w-[68px]" : "w-60"}`}
      >
        <div className={`h-14 flex items-center border-b border-border ${collapsed ? "justify-center px-2" : "px-4"}`}>
          <Link to="/" className="font-semibold tracking-tight text-foreground truncate">
            {collapsed ? "LA" : "Live Admin"}
          </Link>
        </div>
        <nav className="flex-1 p-2 space-y-1">
          <NavItems compact={collapsed} />
        </nav>
        <div className="p-2 border-t border-border">
          <button
            type="button"
            className="flex w-full items-center justify-center gap-2 rounded-lg min-h-10 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
            onClick={() => setCollapsed((v) => !v)}
          >
            <PanelLeft size={18} strokeWidth={1.75} />
            {!collapsed && <span>收起</span>}
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-14 border-b border-border bg-card flex items-center gap-2 px-3 md:px-5 pt-[env(safe-area-inset-top)]">
          <IconButton type="button" className="lg:hidden" onClick={() => setDrawer(true)} aria-label="打开菜单">
            <Menu size={18} />
          </IconButton>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium truncate">{current?.label ?? "Live Admin"}</p>
          </div>
          <IconButton type="button" onClick={onToggle} aria-label="切换主题">
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>
          <div className="relative">
            <Button type="button" variant="outline" className="min-h-10 max-w-[10rem]" onClick={() => setAccountOpen((v) => !v)}>
              <span className="truncate">{me?.username ?? "账号"}</span>
            </Button>
            {accountOpen && (
              <div className="absolute right-0 mt-1 w-44 surface-card p-1 z-40" role="menu">
                <button
                  type="button"
                  className="flex w-full items-center gap-2 rounded-lg px-3 min-h-10 text-sm hover:bg-muted"
                  onClick={() => nav("/settings")}
                >
                  <Settings size={16} />
                  设置
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 rounded-lg px-3 min-h-10 text-sm text-red-600 hover:bg-muted"
                  onClick={logout}
                >
                  <LogOut size={16} />
                  退出登录
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 min-w-0">
          <div className="mx-auto w-full max-w-6xl px-4 py-5 md:px-8 md:py-6">
            <Outlet />
          </div>
        </main>
      </div>

      <Sheet open={drawer} onClose={() => setDrawer(false)} side="left">
        <p className="px-3 py-2 font-semibold tracking-tight">Live Admin</p>
        <nav className="space-y-1">
          <NavItems compact={false} onPick={() => setDrawer(false)} />
        </nav>
        <button
          type="button"
          className="mt-4 flex w-full items-center gap-2 rounded-lg px-3 min-h-11 text-sm text-red-600 hover:bg-muted"
          onClick={logout}
        >
          <LogOut size={16} />
          退出登录
        </button>
      </Sheet>
    </div>
  );
}
