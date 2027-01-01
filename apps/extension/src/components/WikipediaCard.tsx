import { ExternalLink } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { WikipediaNote } from "../types/api";
import { Card } from "./Card";

export interface WikipediaCardProps {
  note: WikipediaNote;
}

/** One sentence copied from Wikipedia, for the reader to compare. It is not part of the verdict. */
export function WikipediaCard({ note }: WikipediaCardProps) {
  const { t, i18n } = useTranslation();
  const muted = { color: "var(--color-text-muted)" };
  const translation = note.lang === i18n.language ? note.translation : "";

  return (
    <Card>
      <h2
        style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
        className="m-0 mb-2 font-semibold"
      >
        {t("wikipedia.title")}
      </h2>
      {translation ? (
        <>
          <p className="m-0 text-sm">{translation}</p>
          <p style={muted} className="m-0 mt-0.5 mb-2 text-xs">
            {t("wikipedia.translated")}
          </p>
        </>
      ) : null}
      <blockquote
        lang="en"
        style={{ borderColor: "var(--color-border)", ...(translation ? muted : {}) }}
        className={`m-0 border-l-2 pl-2 ${translation ? "text-xs" : "text-sm"}`}
      >
        {note.sentence}
      </blockquote>
      <a
        href={note.url}
        target="_blank"
        rel="noopener noreferrer"
        style={{ color: "var(--color-primary)" }}
        className="mt-2 inline-flex items-center gap-1 text-xs font-medium underline"
      >
        <span>{t("wikipedia.source", { title: note.title, date: note.date })}</span>
        <ExternalLink size={12} aria-hidden="true" />
      </a>
      <p style={muted} className="m-0 mt-1 text-xs">
        {t("wikipedia.note")}
      </p>
    </Card>
  );
}
