import { Copy } from "lucide-react";
import { useTranslation } from "react-i18next";

import { replyText } from "../lib/verdict";
import type { EvidenceItemData } from "../types/api";
import { Button } from "./Button";

export interface FactCheckersProps {
  checks: EvidenceItemData[];
  text: string;
  onCopied: (message: string) => void;
}

/** Who rated the post, right under the verdict, and a reply to paste into a group chat. */
export function FactCheckers({ checks, text, onCopied }: FactCheckersProps) {
  const { t } = useTranslation();

  const copyReply = async () => {
    try {
      await navigator.clipboard.writeText(replyText(t, text, checks));
      onCopied(t("reply.copied"));
    } catch {
      onCopied(t("reply.failed"));
    }
  };

  return (
    <div className="flex w-full flex-col items-center gap-2 text-center text-xs">
      <p className="m-0">
        <span style={{ color: "var(--color-text-muted)" }}>{t("result.checkedBy")} </span>
        {checks.map(({ publisher, url }, index) => (
          <span key={publisher}>
            {index > 0 ? ", " : null}
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--color-primary)" }}
              className="font-medium underline"
            >
              {publisher}
            </a>
          </span>
        ))}
      </p>
      <Button variant="secondary" size="sm" icon={<Copy size={13} />} onClick={() => void copyReply()}>
        {t("reply.button")}
      </Button>
    </div>
  );
}
