import type { TFunction } from "i18next";

import type { EvidenceItemData, ReasonItem, VerifyResponse } from "../types/api";

// The first reason found here tells why there is no verdict; the reasons below the verdict say more.
const CAUSES: Array<[reasonId: string, notice: string]> = [
  ["search_unavailable", "uncertain.incomplete"],
  ["ai_check_unavailable", "uncertain.incomplete"], // it may have set aside the right fact-check
  ["sources_disagree", "uncertain.disagree"],
  ["no_text_in_image", "uncertain.notice"],
  ["image_text_not_read", "uncertain.notice"],
  ["no_supporting_sources", "uncertain.unchecked"],
  ["related_factchecks", "uncertain.related"],
];

export function uncertainNotice(reasons: ReasonItem[]): string {
  const ids = new Set(reasons.map(({ id }) => id));
  return CAUSES.find(([id]) => ids.has(id))?.[1] ?? "uncertain.notice";
}

/** The fact-checks whose rating decided the result, one per publisher; none if no rating did. */
export function decidingChecks({ band, evidence }: VerifyResponse): EvidenceItemData[] {
  const stances = new Set(evidence.map(({ stance }) => stance));
  if (band === "uncertain" || (stances.has("supports") && stances.has("contradicts"))) return [];
  const stance = band === "credible" || band === "likely_credible" ? "supports" : "contradicts";
  const byPublisher = new Map<string, EvidenceItemData>();
  for (const item of evidence) {
    if (item.stance === stance && !byPublisher.has(item.publisher)) {
      byPublisher.set(item.publisher, item);
    }
  }
  return [...byPublisher.values()];
}

// The post's own links may lead to the scam it is about, so a reply must not spread them. Any ending
// counts, as scams use unusual ones; a missing space ("shut.online") may so cost a word of the
// quote. "B.Com" and "closed.In Delhi" stay: of the endings in capitals only common ones count.
const LETTER = String.raw`[\p{L}\p{M}\p{N}_-]`;
const LINK = new RegExp(
  [
    String.raw`(?:[hH][tT][tT][pP][sS]?:\/\/|[wW]{3}\.)\S+`,
    String.raw`(?<!${LETTER})(?:${LETTER}+\.)+[a-z]{2,}[/?#]\S*`,
    String.raw`(?<!${LETTER})(?:${LETTER}+\.)*${LETTER}{2,}\.(?:[a-z]{2,}|COM|IN|ORG|NET|XYZ)(?![A-Za-z0-9])(?:[:/?#]\S*)?`,
  ].join("|"),
  "gu",
);

/** An answer to paste into a group chat: the post, who rated it and where to read more. */
export function replyText(t: TFunction, text: string, checks: EvidenceItemData[]): string {
  const letters = Array.from(text.replace(LINK, "…").replace(/\s+/g, " ").trim());
  const claim = letters.length > 120 ? `${letters.slice(0, 120).join("")}…` : letters.join("");
  const isTrue = checks[0].stance === "supports";
  return [
    claim && `“${claim}”`,
    t(isTrue ? "reply.true" : "reply.false"),
    ...checks.slice(0, 2).map(({ publisher, title, url }) => `${publisher}: ${title}\n${url}`),
    !isTrue && t("reply.end"),
  ]
    .filter(Boolean)
    .join("\n\n");
}
