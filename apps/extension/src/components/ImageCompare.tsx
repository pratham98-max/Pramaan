import { ExternalLink, ShieldAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { ImageComparison } from "../types/api";
import { Card } from "./Card";

export interface ImageCompareProps {
  userImageUrl?: string | null;
  comparison: ImageComparison;
}

export function ImageCompare({ userImageUrl, comparison }: ImageCompareProps) {
  const { t } = useTranslation();

  return (
    <Card>
      <div className="flex items-start gap-2">
        <ShieldAlert
          size={16}
          style={{ color: "var(--color-accent)" }}
          className="mt-0.5 shrink-0"
          aria-hidden="true"
        />
        <div className="flex-1">
          <h2 className="m-0 text-sm font-semibold">{t("why.staleTitle")}</h2>
          <p style={{ color: "var(--color-text-muted)" }} className="m-0 mt-1 text-xs">
            {t("why.staleSource", {
              source: comparison.source,
              date: comparison.first_seen_date,
            })}
          </p>
        </div>
      </div>

      <div className="mt-2.5 grid grid-cols-2 gap-2">
        <div
          style={{
            backgroundColor: "var(--color-surface-2)",
            borderRadius: "var(--radius-sm)",
          }}
          className="p-2"
        >
          <span style={{ color: "var(--color-text-muted)" }} className="block text-xs font-medium">
            {t("compare.attached")}
          </span>
          {userImageUrl ? (
            <img
              src={userImageUrl}
              alt={t("compare.attachedAlt")}
              className="mt-1 h-20 w-full rounded object-cover"
            />
          ) : (
            <div className="mt-1 flex h-20 items-center justify-center text-xs">
              {t("compare.noPreview")}
            </div>
          )}
        </div>

        <div
          style={{
            backgroundColor: "var(--color-surface-2)",
            borderRadius: "var(--radius-sm)",
          }}
          className="flex flex-col justify-between p-2"
        >
          <div>
            <span style={{ color: "var(--color-text-muted)" }} className="block text-xs font-medium">
              {t("compare.earlier")}
            </span>
            <p className="m-0 mt-1 text-xs font-semibold">{comparison.source}</p>
            <p style={{ color: "var(--color-text-muted)" }} className="m-0 text-xs">
              {comparison.first_seen_date}
            </p>
          </div>
          <a
            href={comparison.earlier_url}
            target="_blank"
            rel="noopener noreferrer"
            style={{ color: "var(--color-primary)" }}
            className="mt-2 inline-flex items-center gap-1 text-xs font-medium no-underline hover:underline"
          >
            <span>{t("compare.openRecord")}</span>
            <ExternalLink size={12} aria-hidden="true" />
          </a>
        </div>
      </div>
    </Card>
  );
}
