import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

export interface HeatmapOverlayProps {
  originalUrl?: string | null;
  overlayBase64: string;
  altText?: string | null;
}

export function HeatmapOverlay({ originalUrl, overlayBase64, altText }: HeatmapOverlayProps) {
  const { t } = useTranslation();
  const sliderId = useId();
  const [opacity, setOpacity] = useState<number>(50);
  const [showOriginal, setShowOriginal] = useState<boolean>(false);

  const overlaySrc = `data:image/png;base64,${overlayBase64}`;
  const baseSrc = originalUrl || overlaySrc;

  return (
    <div className="flex flex-col gap-2">
      <div
        style={{
          borderColor: "var(--color-border)",
          borderRadius: "var(--radius-sm)",
        }}
        className="relative overflow-hidden border"
      >
        <img
          src={baseSrc}
          alt={altText || t("heatmap.defaultAlt")}
          className="block max-h-48 w-full object-contain"
        />
        {!showOriginal && originalUrl ? (
          <img
            src={overlaySrc}
            alt=""
            aria-hidden="true"
            style={{ opacity: opacity / 100 }}
            className="pointer-events-none absolute inset-0 h-full w-full object-contain"
          />
        ) : null}
      </div>

      <div className="flex items-center justify-between gap-3 text-xs">
        <label htmlFor={sliderId} className="flex flex-1 items-center gap-2">
          <span style={{ color: "var(--color-text-muted)" }}>{t("heatmap.opacity")}</span>
          <input
            id={sliderId}
            type="range"
            min={0}
            max={100}
            value={showOriginal ? 0 : opacity}
            disabled={showOriginal}
            onChange={(e) => setOpacity(Number(e.target.value))}
            className="flex-1 cursor-pointer"
          />
        </label>
        <button
          type="button"
          onClick={() => setShowOriginal((prev) => !prev)}
          style={{
            color: "var(--color-primary)",
            borderColor: "var(--color-border)",
            borderRadius: "var(--radius-sm)",
          }}
          className="cursor-pointer border bg-transparent px-2 py-1 text-xs font-medium"
        >
          {showOriginal ? t("heatmap.showHeatmap") : t("heatmap.showOriginal")}
        </button>
      </div>
      {altText ? (
        <p style={{ color: "var(--color-text-muted)" }} className="m-0 text-xs">
          {altText}
        </p>
      ) : null}
    </div>
  );
}
