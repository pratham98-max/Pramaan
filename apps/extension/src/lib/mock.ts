import type { VerifyResponse } from "../types/api";

export const MOCK_MISLEADING_RESPONSE: VerifyResponse = {
  verification_id: "mock-mr-flood-01",
  detected_lang: "mr",
  score: 24,
  band: "likely_false",
  insufficient_evidence: false,
  branches: {
    text: { score: 0.28, status: "ok", summary: "High misinformation phrasing" },
    image: { score: 0.35, status: "ok", summary: "Archival reuse suspected (stub)" },
    consistency: { score: 0.22, status: "ok", summary: "Low caption-image match (stub)" },
    metadata: { score: 0.3, status: "ok", summary: "Date mismatch flagged" },
    retrieval: { score: 0.18, status: "ok", summary: "Contradicted by 2 sources" },
  },
  reasons: [
    {
      id: "stale-image",
      icon: "clock",
      text: "Attached photo appeared online in Nov 2021 (>30 days earlier).",
      detail: "Reverse-image check links this flood image to an older Chennai report.",
    },
    {
      id: "contradicting-factcheck",
      icon: "mismatch",
      text: "Claim conflicts with two verified regional fact-checks.",
      detail: "BOOM Live and PIB Fact Check flagged similar forwarded captions.",
    },
    {
      id: "text-sensational",
      icon: "source",
      text: "Urgent forwarding cues elevate misinformation likelihood.",
      detail: null,
    },
  ],
  evidence: [
    {
      title: "Fact Check: 2021 Chennai flood photo falsely linked to Pune rains",
      url: "https://www.boomlive.in/fact-check/placeholder-stub-entry",
      publisher: "BOOM Live",
      date: "2024-07-18",
      stance: "contradicts",
      similarity: 0.89,
    },
    {
      title: "PIB Fact Check: Official clarification on viral monsoon forward",
      url: "https://pib.gov.in/PressReleasePage.aspx?PRID=000000",
      publisher: "PIB Fact Check",
      date: "2024-07-19",
      stance: "contradicts",
      similarity: 0.81,
    },
  ],
  explanations: {
    token_highlights: [
      { token: "पुणे", weight: 0.35, start: 0, end: 4 },
      { token: "flood", weight: -0.78, start: 19, end: 24 },
      { token: "viral", weight: -0.64, start: 33, end: 38 },
    ],
    gradcam_alt: "Placeholder Grad-CAM heatmap focus around flooded street region.",
    stale_image_flag: true,
    image_compare: {
      earlier_url: "https://www.boomlive.in/fact-check/placeholder-stub-image",
      source: "BOOM Live Archive",
      first_seen_date: "2021-11-12",
    },
  },
  model_versions: {
    pipeline: "0.1.0-stub",
    text: "xlm-roberta-base",
    image: "google/vit-base-patch16-224",
  },
  latency_ms: 42,
  is_stub: true,
};

export const MOCK_UNCERTAIN_RESPONSE: VerifyResponse = {
  verification_id: "mock-uncertain-02",
  detected_lang: "en",
  score: 50,
  band: "uncertain",
  insufficient_evidence: true,
  branches: {
    text: { score: 0.52, status: "ok", summary: "Neutral claim structure" },
    image: { score: 0.0, status: "skipped", summary: "No image attached" },
    consistency: { score: 0.0, status: "skipped", summary: "Requires image" },
    metadata: { score: 0.5, status: "ok", summary: "No publisher metadata" },
    retrieval: { score: 0.12, status: "ok", summary: "No matching evidence found" },
  },
  reasons: [
    {
      id: "no-evidence",
      icon: "source",
      text: "Insufficient corroborating sources found in current corpus.",
      detail: "Add a credible article link or image to run full cross-referencing.",
    },
  ],
  evidence: [],
  explanations: {
    token_highlights: [],
    stale_image_flag: false,
  },
  model_versions: {
    pipeline: "0.1.0-stub",
    text: "xlm-roberta-base",
  },
  latency_ms: 19,
  is_stub: true,
};
