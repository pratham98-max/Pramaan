import { useTranslation } from "react-i18next";

import { BAND_META } from "../lib/bands";
import type { VerdictBand } from "../types/api";
import { VerdictBadge } from "./VerdictBadge";

export interface ScoreGaugeProps {
  score: number;
  band: VerdictBand;
}

export function ScoreGauge({ score, band }: ScoreGaugeProps) {
  const { t } = useTranslation();
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const meta = BAND_META[band];

  const radius = 64;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - clamped / 100);
  const bandLabel = t(meta.i18nKey);

  return (
    <div
      role="meter"
      aria-valuenow={clamped}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuetext={t("verdict.meterText", { score: clamped, band: bandLabel })}
      className="flex flex-col items-center gap-2"
    >
      <div className="relative flex flex-col items-center">
        <svg
          width="160"
          height="92"
          viewBox="0 0 160 92"
          aria-hidden="true"
          className="overflow-visible"
        >
          <path
            d="M 16 80 A 64 64 0 0 1 144 80"
            fill="none"
            stroke="var(--color-surface-2)"
            strokeWidth="12"
            strokeLinecap="round"
          />
          <path
            d="M 16 80 A 64 64 0 0 1 144 80"
            fill="none"
            stroke={meta.colorVar}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            style={{ transition: "stroke-dashoffset 500ms ease-out" }}
          />
        </svg>
        <div
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "var(--text-display-size)",
            lineHeight: "var(--text-display-lh)",
            color: "var(--color-text)",
          }}
          className="-mt-11 font-semibold tabular-nums"
        >
          {clamped}
        </div>
      </div>
      <VerdictBadge band={band} />
    </div>
  );
}
