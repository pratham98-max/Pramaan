import type { VerifyResponse } from "../types/api";

// For the tests only, never shown to a user: every publisher, fact-check and link below is fictional.

export const MOCK_MISLEADING_RESPONSE: VerifyResponse = {
  verification_id: "mock-mr-flood-01",
  detected_lang: "mr",
  score: 24,
  band: "likely_false",
  insufficient_evidence: false,
  branches: {
    text: { score: 0.28, status: "ok", summary: "High misinformation phrasing" },
    image: { score: 0.35, status: "ok", summary: "Archival reuse suspected (demo)" },
    consistency: { score: 0.22, status: "ok", summary: "Low caption-image match (demo)" },
    metadata: { score: 0.3, status: "ok", summary: "Date mismatch flagged" },
    retrieval: { score: 0.18, status: "ok", summary: "Contradicted by 2 sources" },
  },
  reasons: [
    {
      id: "stale_image",
      icon: "clock",
      text: "Attached photo appeared online in Nov 2021 (>30 days earlier).",
      detail: "Reverse-image check links this flood image to an older Chennai report.",
    },
    {
      id: "contradicting_sources",
      icon: "mismatch",
      text: "Claim conflicts with two sample fact-checks (demo).",
      detail: "Demo data: two fictional fact-checks flag similar captions.",
    },
  ],
  evidence: [
    {
      title: "DEMO: 2021 flood photo falsely linked to Pune rains",
      url: "https://example.org/demo/fact-check-a",
      publisher: "Sample Checker A (demo)",
      date: "2024-07-18",
      stance: "contradicts",
      similarity: 0.89,
    },
    {
      title: "DEMO: Clarification on viral monsoon forward",
      url: "https://example.org/demo/fact-check-b",
      publisher: "Sample Checker B (demo)",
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
    gradcam_alt: "Visual attention is concentrated in the middle-center region of the image.",
    stale_image_flag: true,
    image_compare: {
      earlier_url: "https://example.org/demo/earlier-image",
      source: "Sample archive (demo)",
      first_seen_date: "2021-11-12",
    },
  },
  model_versions: {
    pipeline: "0.1.0-demo",
    text: "xlm-roberta-base",
    image: "google/vit-base-patch16-224",
  },
  latency_ms: 42,
  is_stub: true,
};
