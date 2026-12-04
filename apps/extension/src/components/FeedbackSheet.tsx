import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import type { FeedbackLabel } from "../types/api";
import { Button } from "./Button";

export interface FeedbackSheetProps {
  open: boolean;
  submitting: boolean;
  onClose: () => void;
  onSubmit: (label: FeedbackLabel, note: string) => void;
}

const OPTIONS: Array<{ value: FeedbackLabel; labelKey: string }> = [
  { value: "credible", labelKey: "feedback.optionCredible" },
  { value: "misleading", labelKey: "feedback.optionMisleading" },
  { value: "uncertain", labelKey: "feedback.optionUncertain" },
];

export function FeedbackSheet({ open, submitting, onClose, onSubmit }: FeedbackSheetProps) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<FeedbackLabel>("misleading");
  const [note, setNote] = useState<string>("");

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="feedback-sheet-title"
      className="fixed inset-0 z-40 flex items-end justify-center bg-black/40 p-2"
    >
      <div
        style={{
          backgroundColor: "var(--color-surface)",
          borderColor: "var(--color-border)",
          borderRadius: "var(--radius-lg)",
          boxShadow: "var(--shadow-2)",
          padding: "var(--space-4)",
        }}
        className="w-full max-w-[390px] border"
      >
        <div className="flex items-center justify-between gap-2">
          <h2 id="feedback-sheet-title" className="m-0 text-sm font-semibold">
            {t("feedback.title")}
          </h2>
          <button
            type="button"
            aria-label={t("feedback.close")}
            onClick={onClose}
            style={{ color: "var(--color-text-muted)" }}
            className="cursor-pointer rounded border-0 bg-transparent p-1"
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>

        <fieldset className="m-0 mt-3 flex flex-col gap-2 border-0 p-0">
          <legend style={{ color: "var(--color-text-muted)" }} className="mb-1 text-xs">
            {t("feedback.prompt")}
          </legend>
          {OPTIONS.map((opt) => (
            <label
              key={opt.value}
              style={{
                backgroundColor: "var(--color-surface-2)",
                borderRadius: "var(--radius-sm)",
              }}
              className="flex cursor-pointer items-center gap-2 px-3 py-2 text-xs font-medium"
            >
              <input
                type="radio"
                name="feedback-label"
                value={opt.value}
                checked={selected === opt.value}
                onChange={() => setSelected(opt.value)}
              />
              <span>{t(opt.labelKey)}</span>
            </label>
          ))}
        </fieldset>

        <textarea
          rows={2}
          maxLength={1000}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={t("feedback.notePlaceholder")}
          aria-label={t("feedback.noteLabel")}
          style={{
            backgroundColor: "var(--color-bg)",
            color: "var(--color-text)",
            borderColor: "var(--color-border)",
            borderRadius: "var(--radius-sm)",
          }}
          className="mt-3 w-full resize-none border p-2 text-xs"
        />

        <div className="mt-3 flex justify-end gap-2">
          <Button variant="secondary" size="sm" onClick={onClose}>
            {t("feedback.cancel")}
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={submitting}
            onClick={() => onSubmit(selected, note)}
          >
            {submitting ? t("feedback.submitting") : t("feedback.submit")}
          </Button>
        </div>
      </div>
    </div>
  );
}
