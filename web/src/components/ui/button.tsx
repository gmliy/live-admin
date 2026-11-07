import { cn } from "../../lib/utils";

type Props = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "ghost" | "outline" | "danger";
};

export function Button({ className, variant = "default", ...props }: Props) {
  const variants = {
    default: "bg-primary text-primary-foreground shadow-sm hover:opacity-90",
    outline: "border border-border bg-card text-foreground shadow-sm hover:bg-muted/50",
    ghost: "text-foreground hover:bg-muted/60",
    danger: "bg-red-600 text-white hover:bg-red-700 shadow-sm",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center rounded-lg px-3 py-2 text-sm font-medium transition-colors disabled:opacity-50",
        variants[variant],
        className
      )}
      {...props}
    />
  );
}
