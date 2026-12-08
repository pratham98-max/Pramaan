import type { KeyboardEvent } from "react";

export interface TabOption<T extends string> {
  id: T;
  label: string;
}

export interface TabsProps<T extends string> {
  tabs: Array<TabOption<T>>;
  active: T;
  onChange: (next: T) => void;
}

export function Tabs<T extends string>({ tabs, active, onChange }: TabsProps<T>) {
  const handleKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (event.key === "ArrowRight") {
      event.preventDefault();
      const next = tabs[(index + 1) % tabs.length];
      onChange(next.id);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      const prev = tabs[(index - 1 + tabs.length) % tabs.length];
      onChange(prev.id);
    }
  };

  return (
    <div
      role="tablist"
      style={{
        backgroundColor: "var(--color-surface-2)",
        borderRadius: "var(--radius-md)",
        padding: "var(--space-1)",
      }}
      className="grid grid-cols-3 gap-1"
    >
      {tabs.map((tab, idx) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            role="tab"
            type="button"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
            onKeyDown={(e) => handleKeyDown(e, idx)}
            style={{
              backgroundColor: selected ? "var(--color-surface)" : "transparent",
              color: selected ? "var(--color-text)" : "var(--color-text-muted)",
              borderRadius: "var(--radius-sm)",
              boxShadow: selected ? "var(--shadow-1)" : "none",
            }}
            className="min-h-[32px] cursor-pointer border-0 px-2 py-1 text-xs font-semibold transition-colors"
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
