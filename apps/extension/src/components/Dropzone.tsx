import { ImagePlus, X } from "lucide-react";
import { type DragEvent, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

const MAX_BYTES = 5 * 1024 * 1024;
const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);

export interface DropzoneProps {
  file: File | null;
  previewUrl: string | null;
  previewLabel?: string | null;
  onSelect: (file: File | null) => void;
}

export function Dropzone({ file, previewUrl, previewLabel, onSelect }: DropzoneProps) {
  const { t } = useTranslation();
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const handleFile = (candidate: File | null) => {
    if (!candidate) return;
    if (!ALLOWED_TYPES.has(candidate.type)) {
      setErrorMsg(t("dropzone.invalidType"));
      return;
    }
    if (candidate.size > MAX_BYTES) {
      setErrorMsg(t("dropzone.tooLarge"));
      return;
    }
    setErrorMsg(null);
    onSelect(candidate);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files?.[0] ?? null;
    handleFile(dropped);
  };

  if ((file || previewLabel) && previewUrl) {
    return (
      <div
        style={{
          backgroundColor: "var(--color-surface-2)",
          borderColor: "var(--color-border)",
          borderRadius: "var(--radius-sm)",
        }}
        className="mt-2 flex items-center justify-between gap-2 border p-2"
      >
        <div className="flex min-w-0 items-center gap-2">
          <img
            src={previewUrl}
            alt={t("dropzone.previewAlt")}
            className="h-10 w-10 shrink-0 rounded object-cover"
          />
          <span className="truncate text-xs font-medium">{file?.name ?? previewLabel}</span>
        </div>
        <button
          type="button"
          aria-label={t("dropzone.remove")}
          onClick={() => {
            setErrorMsg(null);
            onSelect(null);
          }}
          style={{
            backgroundColor: "var(--color-surface)",
            color: "var(--color-text)",
            borderColor: "var(--color-border)",
            borderRadius: "var(--radius-sm)",
          }}
          className="flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center border"
        >
          <X size={14} aria-hidden="true" />
        </button>
      </div>
    );
  }

  return (
    <div className="mt-2">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        style={{
          borderColor: dragging ? "var(--color-primary)" : "var(--color-border)",
          backgroundColor: dragging ? "var(--color-surface-2)" : "transparent",
          borderRadius: "var(--radius-sm)",
        }}
        className="border border-dashed p-2.5 text-center transition-colors"
      >
        <input
          id={inputId}
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
        />
        <label
          htmlFor={inputId}
          style={{ color: "var(--color-text-muted)" }}
          className="flex cursor-pointer items-center justify-center gap-2 text-xs font-medium"
        >
          <ImagePlus size={15} style={{ color: "var(--color-primary)" }} aria-hidden="true" />
          <span>{t("dropzone.prompt")}</span>
        </label>
      </div>
      {errorMsg ? (
        <p role="alert" style={{ color: "var(--verdict-false)" }} className="m-0 mt-1 text-xs">
          {errorMsg}
        </p>
      ) : null}
    </div>
  );
}
