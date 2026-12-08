import { Shield } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Card } from "./Card";

export function EmptyState() {
  const { t } = useTranslation();

  return (
    <Card className="flex flex-col items-center gap-2 text-center">
      <div
        style={{
          backgroundColor: "var(--color-surface-2)",
          color: "var(--color-primary)",
          borderRadius: "var(--radius-full)",
        }}
        className="flex h-10 w-10 items-center justify-center"
        aria-hidden="true"
      >
        <Shield size={20} />
      </div>
      <h2
        style={{ fontFamily: "var(--font-serif)", fontSize: "var(--text-h2-size)" }}
        className="m-0 font-semibold"
      >
        {t("empty.title")}
      </h2>
      <p style={{ color: "var(--color-text-muted)" }} className="m-0 text-xs">
        {t("empty.body")}
      </p>
    </Card>
  );
}
