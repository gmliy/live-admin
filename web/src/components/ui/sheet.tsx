import { ReactNode, useEffect } from "react";
import { cn } from "../../lib/utils";

export function Sheet({
  open,
  onClose,
  children,
  side = "bottom",
}: {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  side?: "bottom" | "left";
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true">
      <button type="button" className="absolute inset-0 bg-black/50" aria-label="关闭" onClick={onClose} />
      <div
        className={cn(
          "absolute bg-card border border-border shadow-lg max-h-[85vh] overflow-auto",
          side === "bottom"
            ? "left-0 right-0 bottom-0 rounded-t-xl p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]"
            : "left-0 top-0 bottom-0 w-[min(100%,20rem)] p-4"
        )}
      >
        {children}
      </div>
    </div>
  );
}
