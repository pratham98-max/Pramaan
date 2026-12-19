import { useEffect } from "react";

export interface ToastProps {
  message: string | null;
  onDismiss: () => void;
}

export function Toast({ message, onDismiss }: ToastProps) {
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(onDismiss, 4000);
    return () => window.clearTimeout(timer);
  }, [message, onDismiss]);

  if (!message) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        backgroundColor: "var(--color-text)",
        color: "var(--color-bg)",
        borderRadius: "var(--radius-md)",
        boxShadow: "var(--shadow-2)",
      }}
      className="pointer-events-none fixed top-2 left-1/2 z-50 -translate-x-1/2 px-3 py-2 text-xs font-medium"
    >
      {message}
    </div>
  );
}
