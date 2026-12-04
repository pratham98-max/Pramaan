import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

export type ButtonVariant = "primary" | "secondary" | "ghost";
export type ButtonSize = "md" | "sm";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: ReactNode;
  children: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = "primary",
    size = "md",
    icon,
    children,
    className = "",
    disabled,
    type = "button",
    ...rest
  },
  ref
) {
  const heightClass = size === "sm" ? "min-h-[32px] px-3 text-xs" : "min-h-[40px] px-4 text-sm";

  const variantStyle: Record<ButtonVariant, React.CSSProperties> = {
    primary: {
      backgroundColor: "var(--color-primary)",
      color: "var(--color-primary-contrast)",
      border: "1px solid transparent",
    },
    secondary: {
      backgroundColor: "var(--color-surface)",
      color: "var(--color-text)",
      border: "1px solid var(--color-border)",
    },
    ghost: {
      backgroundColor: "transparent",
      color: "var(--color-primary)",
      border: "1px solid transparent",
    },
  };

  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled}
      aria-disabled={disabled || undefined}
      style={variantStyle[variant]}
      className={[
        "inline-flex items-center justify-center gap-2 font-medium transition-transform duration-75",
        "rounded-[var(--radius-md)]",
        "enabled:hover:brightness-95 enabled:active:scale-[0.98] enabled:cursor-pointer",
        "disabled:opacity-45 disabled:cursor-not-allowed",
        heightClass,
        className,
      ].join(" ")}
      {...rest}
    >
      {icon ? <span aria-hidden="true" className="inline-flex shrink-0">{icon}</span> : null}
      <span>{children}</span>
    </button>
  );
});
