import { useTranslation } from "react-i18next";

import type { SupportedLang } from "../types/api";

export interface LanguageSwitcherProps {
  value: SupportedLang;
  onChange: (lang: SupportedLang) => void;
}

const LANGUAGES: Array<{ code: SupportedLang; nativeName: string }> = [
  { code: "en", nativeName: "English" },
  { code: "mr", nativeName: "मराठी" },
  { code: "hi", nativeName: "हिन्दी" },
  { code: "ta", nativeName: "தமிழ்" },
  { code: "bn", nativeName: "বাংলা" },
];

export function LanguageSwitcher({ value, onChange }: LanguageSwitcherProps) {
  const { t } = useTranslation();

  return (
    <select
      aria-label={t("header.languageLabel")}
      value={value}
      onChange={(e) => onChange(e.target.value as SupportedLang)}
      style={{
        backgroundColor: "var(--color-surface)",
        color: "var(--color-text)",
        borderColor: "var(--color-border)",
        borderRadius: "var(--radius-sm)",
      }}
      className="h-8 cursor-pointer border px-2 py-1 text-xs font-medium"
    >
      {LANGUAGES.map((lang) => (
        <option key={lang.code} value={lang.code}>
          {lang.nativeName}
        </option>
      ))}
    </select>
  );
}
