import { useTranslation } from "react-i18next";

import type { TokenHighlight } from "../types/api";

export interface TextHighlightProps {
  text: string;
  highlights: TokenHighlight[];
}

export function TextHighlight({ text, highlights }: TextHighlightProps) {
  const { t } = useTranslation();

  if (!highlights.length) {
    return (
      <p className="m-0 text-xs" style={{ color: "var(--color-text-muted)" }}>
        {text}
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-1.5 text-xs">
        {highlights.map((item, idx) => {
          const isRisk = item.weight < 0;
          return (
            <mark
              key={`${item.token}-${idx}`}
              style={{
                backgroundColor: isRisk
                  ? "var(--color-highlight-risk)"
                  : "var(--color-highlight-safe)",
                color: "var(--color-text)",
                borderRadius: "var(--radius-sm)",
              }}
              className="px-2 py-0.5 font-medium"
            >
              {item.token}
            </mark>
          );
        })}
      </div>
      <div
        style={{ color: "var(--color-text-muted)" }}
        className="flex items-center gap-3 text-xs"
      >
        <span className="inline-flex items-center gap-1">
          <span
            style={{ backgroundColor: "var(--color-highlight-risk)" }}
            className="inline-block h-2.5 w-2.5 rounded-sm"
            aria-hidden="true"
          />
          {t("why.highlightsLegendRisk")}
        </span>
        <span className="inline-flex items-center gap-1">
          <span
            style={{ backgroundColor: "var(--color-highlight-safe)" }}
            className="inline-block h-2.5 w-2.5 rounded-sm"
            aria-hidden="true"
          />
          {t("why.highlightsLegendSafe")}
        </span>
      </div>
    </div>
  );
}
