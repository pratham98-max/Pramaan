import { ExternalLink } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { EvidenceItemData, EvidenceStance } from "../types/api";
import { Badge } from "./Badge";
import { Card } from "./Card";

export interface EvidenceItemProps {
  item: EvidenceItemData;
}

function getStanceColors(stance: EvidenceStance): { color: string; bg: string } {
  switch (stance) {
    case "supports":
      return { color: "var(--verdict-credible)", bg: "var(--verdict-credible-bg)" };
    case "contradicts":
      return { color: "var(--verdict-false)", bg: "var(--verdict-false-bg)" };
    default:
      return { color: "var(--color-primary)", bg: "var(--color-surface-2)" };
  }
}

export function EvidenceItem({ item }: EvidenceItemProps) {
  const { t } = useTranslation();
  const stanceStyle = getStanceColors(item.stance);
  const pct = Math.round(item.similarity * 100);

  return (
    <Card as="article" className="transition-colors hover:border-[var(--color-primary)]">
      <div className="flex items-center justify-between gap-2">
        <span
          style={{ color: "var(--color-text-muted)" }}
          className="text-xs font-medium"
        >
          {item.publisher} · {item.date}
        </span>
        <Badge color={stanceStyle.color} backgroundColor={stanceStyle.bg}>
          {t(`stance.${item.stance}`)}
        </Badge>
      </div>

      <a
        href={item.url}
        target="_blank"
        rel="noopener noreferrer"
        style={{ color: "var(--color-text)" }}
        className="mt-1.5 flex items-start justify-between gap-2 text-sm font-medium no-underline hover:underline"
      >
        <span className="line-clamp-2">{item.title}</span>
        <ExternalLink
          size={14}
          aria-hidden="true"
          style={{ color: "var(--color-primary)" }}
          className="mt-1 shrink-0"
        />
      </a>

      <div
        style={{ color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
        className="mt-2 text-xs"
      >
        {t("similarity", { pct })}
      </div>
    </Card>
  );
}
