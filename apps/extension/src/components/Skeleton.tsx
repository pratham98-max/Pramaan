import { useTranslation } from "react-i18next";

import { Button } from "./Button";
import { Card } from "./Card";

export interface SkeletonProps {
  onCancel?: () => void;
}

const LOADING_STEPS = [
  "loading.reading",
  "loading.text",
  "loading.image",
  "loading.evidence",
  "loading.combining",
] as const;

export function Skeleton({ onCancel }: SkeletonProps) {
  const { t } = useTranslation();

  return (
    <div aria-live="polite" aria-busy="true" className="flex flex-col gap-3">
      <Card>
        <div className="flex flex-col items-center gap-3">
          <div className="pramaan-skeleton h-20 w-40 rounded-full" />
          <div className="pramaan-skeleton h-6 w-28" />
        </div>
        <ul className="mt-4 flex list-none flex-col gap-2 p-0">
          {LOADING_STEPS.map((key, idx) => (
            <li
              key={key}
              style={{ color: idx < 2 ? "var(--color-text)" : "var(--color-text-muted)" }}
              className="flex items-center gap-2 text-xs"
            >
              <span
                style={{
                  backgroundColor: idx < 2 ? "var(--color-primary)" : "var(--color-border)",
                }}
                className="inline-block h-2 w-2 rounded-full"
                aria-hidden="true"
              />
              <span>{t(key)}</span>
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <div className="pramaan-skeleton h-4 w-32" />
        <div className="pramaan-skeleton mt-3 h-10 w-full" />
        <div className="pramaan-skeleton mt-2 h-10 w-full" />
      </Card>
      {onCancel ? (
        <Button variant="secondary" size="sm" onClick={onCancel}>
          {t("input.cancelBtn")}
        </Button>
      ) : null}
    </div>
  );
}
