import { AlertTriangle, CheckCircle2, HelpCircle, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";

import { BAND_META } from "../lib/bands";
import type { VerdictBand } from "../types/api";
import { Badge } from "./Badge";

export interface VerdictBadgeProps {
  band: VerdictBand;
}

export function VerdictBadge({ band }: VerdictBadgeProps) {
  const { t } = useTranslation();
  const meta = BAND_META[band];

  const IconComponent =
    band === "credible" || band === "likely_credible"
      ? CheckCircle2
      : band === "uncertain"
        ? HelpCircle
        : band === "likely_false"
          ? AlertTriangle
          : XCircle;

  return (
    <Badge color={meta.colorVar} backgroundColor={meta.bgVar}>
      <IconComponent size={14} aria-hidden="true" />
      <span>{t(meta.i18nKey)}</span>
    </Badge>
  );
}
