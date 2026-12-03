import type { ReactNode } from "react";

export interface BadgeProps {
  children: ReactNode;
  color?: string;
  backgroundColor?: string;
  className?: string;
}

export function Badge({
  children,
  color = "var(--color-text)",
  backgroundColor = "var(--color-surface-2)",
  className = "",
}: BadgeProps) {
  return (
    <span
      style={{
        color,
        backgroundColor,
        borderRadius: "var(--radius-full)",
        fontSize: "var(--text-small-size)",
        lineHeight: "var(--text-small-lh)",
      }}
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 font-medium ${className}`}
    >
      {children}
    </span>
  );
}
