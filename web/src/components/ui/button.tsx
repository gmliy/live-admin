import { cn } from "../../lib/utils";

type Props = React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "default" | "ghost" | "danger" };

export function Button({ className, variant = "default", ...props }: Props) {
  const variants = {
    default: "bg-primary text-primary-foreground hover:opacity-90",
    ghost: "hover:bg-muted",
    danger: "bg-red-600 text-white hover:bg-red-700",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center rounded-md px-3 py-2 text-sm font-medium disabled:opacity-50",
        variants[variant],
        className
      )}
      {...props}
    />
  );
}
