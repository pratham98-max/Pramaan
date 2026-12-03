import { useTranslation } from "react-i18next";

import type { BranchesOutput } from "../types/api";

export interface BranchBreakdownProps {
  branches: BranchesOutput;
}

const BRANCH_KEYS: Array<keyof BranchesOutput> = [
  "text",
  "image",
  "consistency",
  "metadata",
  "retrieval",
];

export function BranchBreakdown({ branches }: BranchBreakdownProps) {
  const { t } = useTranslation();

  return (
    <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
      {BRANCH_KEYS.map((key) => {
        const branch = branches[key];
        const pct = Math.round(branch.score * 100);
        const isSkipped = branch.status !== "ok";
        return (
          <li key={key} className="flex flex-col gap-1">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium">{t(`why.branch.${key}`)}</span>
              <span style={{ color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}>
                {isSkipped ? branch.status : `${pct}%`}
              </span>
            </div>
            <div
              style={{
                backgroundColor: "var(--color-surface-2)",
                borderRadius: "var(--radius-full)",
              }}
              className="h-2 w-full overflow-hidden"
            >
              <div
                style={{
                  width: isSkipped ? "0%" : `${pct}%`,
                  backgroundColor: "var(--color-primary)",
                  borderRadius: "var(--radius-full)",
                }}
                className="h-full transition-all duration-300"
              />
            </div>
            <span style={{ color: "var(--color-text-muted)" }} className="text-xs">
              {branch.summary}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
