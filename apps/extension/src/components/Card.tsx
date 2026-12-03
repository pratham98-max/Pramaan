import type { HTMLAttributes, ReactNode } from "react";

export interface CardProps extends HTMLAttributes<HTMLElement> {
  children: ReactNode;
  as?: "section" | "div" | "article";
}

export function Card({ children, as: Tag = "section", className = "", style, ...rest }: CardProps) {
  return (
    <Tag
      style={{
        backgroundColor: "var(--color-surface)",
        borderColor: "var(--color-border)",
        borderRadius: "var(--radius-md)",
        padding: "var(--space-4)",
        boxShadow: "var(--shadow-1)",
        ...style,
      }}
      className={`border ${className}`}
      {...rest}
    >
      {children}
    </Tag>
  );
}
