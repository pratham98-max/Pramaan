import type { VerdictBand } from "../types/api";

export interface BandMeta {
  band: VerdictBand;
  colorVar: string;
  bgVar: string;
  symbol: string;
  i18nKey: string;
}

export const BAND_META: Record<VerdictBand, BandMeta> = {
  credible: {
    band: "credible",
    colorVar: "var(--verdict-credible)",
    bgVar: "var(--verdict-credible-bg)",
    symbol: "✓",
    i18nKey: "verdict.credible",
  },
  likely_credible: {
    band: "likely_credible",
    colorVar: "var(--verdict-likely-credible)",
    bgVar: "var(--verdict-likely-credible-bg)",
    symbol: "✓",
    i18nKey: "verdict.likely_credible",
  },
  uncertain: {
    band: "uncertain",
    colorVar: "var(--verdict-uncertain)",
    bgVar: "var(--verdict-uncertain-bg)",
    symbol: "?",
    i18nKey: "verdict.uncertain",
  },
  likely_false: {
    band: "likely_false",
    colorVar: "var(--verdict-likely-false)",
    bgVar: "var(--verdict-likely-false-bg)",
    symbol: "!",
    i18nKey: "verdict.likely_false",
  },
  false: {
    band: "false",
    colorVar: "var(--verdict-false)",
    bgVar: "var(--verdict-false-bg)",
    symbol: "✕",
    i18nKey: "verdict.false",
  },
};

export function getBandFromScore(score: number, insufficientEvidence: boolean): VerdictBand {
  if (insufficientEvidence) {
    return "uncertain";
  }
  if (score >= 80) return "credible";
  if (score >= 60) return "likely_credible";
  if (score >= 40) return "uncertain";
  if (score >= 20) return "likely_false";
  return "false";
}
