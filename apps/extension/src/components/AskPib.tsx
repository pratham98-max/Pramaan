import { ExternalLink } from "lucide-react";
import { useTranslation } from "react-i18next";

import { pibLink } from "../lib/pib";

export interface AskPibProps {
  text: string;
  hasImage: boolean;
}

export function AskPib({ text, hasImage }: AskPibProps) {
  const { t } = useTranslation();

  return (
    <div className="flex w-full flex-col items-center gap-1 text-center">
      <a
        href={pibLink(text)}
        target="_blank"
        rel="noopener noreferrer"
        style={{
          backgroundColor: "var(--color-surface)",
          borderColor: "var(--color-border)",
          borderRadius: "var(--radius-md)",
          color: "var(--color-text)",
        }}
        className="inline-flex min-h-[32px] items-center justify-center gap-2 border px-3 py-1 text-xs font-medium no-underline hover:underline"
      >
        <span>{t("pib.button")}</span>
        <ExternalLink size={13} style={{ color: "var(--color-primary)" }} aria-hidden="true" />
      </a>
      <p style={{ color: "var(--color-text-muted)" }} className="m-0 text-xs">
        {t("pib.hint")} {text.trim() ? t("pib.filled") : null} {hasImage ? t("pib.addPicture") : null}
      </p>
    </div>
  );
}
