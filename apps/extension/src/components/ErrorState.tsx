import { AlertOctagon, RefreshCw } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { ApiErrorKind } from "../lib/api";
import { Button } from "./Button";
import { Card } from "./Card";

export interface ErrorStateProps {
  kind: ApiErrorKind;
  onRetry: () => void;
  onUseMock?: () => void;
}

export function ErrorState({ kind, onRetry, onUseMock }: ErrorStateProps) {
  const { t } = useTranslation();

  return (
    <Card role="alert" aria-live="polite" className="flex flex-col gap-3">
      <div className="flex items-start gap-2.5">
        <AlertOctagon
          size={20}
          style={{ color: "var(--verdict-false)" }}
          className="mt-0.5 shrink-0"
          aria-hidden="true"
        />
        <div className="flex flex-col gap-1">
          <h2 className="m-0 text-sm font-semibold">{t(`error.${kind}.title`)}</h2>
          <p style={{ color: "var(--color-text-muted)" }} className="m-0 text-xs">
            {t(`error.${kind}.body`)}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" size="sm" icon={<RefreshCw size={14} />} onClick={onRetry}>
          {t("error.retry")}
        </Button>
        {onUseMock ? (
          <Button variant="secondary" size="sm" onClick={onUseMock}>
            {t("error.useMock")}
          </Button>
        ) : null}
      </div>
    </Card>
  );
}
