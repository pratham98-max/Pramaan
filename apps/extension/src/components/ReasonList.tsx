import { ChevronDown, Clock, FileSearch, Image as ImageIcon, ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { ReasonIcon, ReasonItem } from "../types/api";

export interface ReasonListProps {
  reasons: ReasonItem[];
}

function getReasonIcon(icon: ReasonIcon) {
  switch (icon) {
    case "match":
      return <ShieldCheck size={16} style={{ color: "var(--verdict-credible)" }} aria-hidden="true" />;
    case "mismatch":
      return <ShieldAlert size={16} style={{ color: "var(--verdict-false)" }} aria-hidden="true" />;
    case "clock":
      return <Clock size={16} style={{ color: "var(--color-accent)" }} aria-hidden="true" />;
    case "image":
      return <ImageIcon size={16} style={{ color: "var(--color-primary)" }} aria-hidden="true" />;
    case "source":
    default:
      return <FileSearch size={16} style={{ color: "var(--color-primary)" }} aria-hidden="true" />;
  }
}

export function ReasonList({ reasons }: ReasonListProps) {
  const { t } = useTranslation();
  const [openId, setOpenId] = useState<string | null>(
    () => reasons.find((r) => r.id.startsWith("mm_llm_") && Boolean(r.detail))?.id ?? null
  );
  const items = reasons.slice(0, 5);

  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {items.map((reason) => {
        const isOpen = openId === reason.id;
        return (
          <li
            key={reason.id}
            style={{
              backgroundColor: "var(--color-surface-2)",
              borderRadius: "var(--radius-sm)",
            }}
            className="px-3 py-2"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-start gap-2">
                <span className="mt-0.5 shrink-0">{getReasonIcon(reason.icon)}</span>
                <span className="text-sm">{reason.text}</span>
              </div>
              {reason.detail ? (
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-label={t("reason.toggle")}
                  onClick={() => setOpenId(isOpen ? null : reason.id)}
                  style={{ color: "var(--color-text-muted)" }}
                  className="shrink-0 rounded p-1 hover:opacity-80"
                >
                  <ChevronDown
                    size={16}
                    className={`transition-transform ${isOpen ? "rotate-180" : ""}`}
                    aria-hidden="true"
                  />
                </button>
              ) : null}
            </div>
            {isOpen && reason.detail ? (
              <p
                style={{ color: "var(--color-text-muted)" }}
                className="mt-1.5 pl-6 text-xs leading-relaxed"
              >
                {reason.detail}
              </p>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
