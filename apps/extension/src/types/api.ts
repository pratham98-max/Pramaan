export type SupportedLang = "en" | "mr" | "hi" | "ta" | "bn";

export type VerdictBand =
  | "credible"
  | "likely_credible"
  | "uncertain"
  | "likely_false"
  | "false";

export type BranchStatus = "ok" | "skipped" | "unavailable";

export type ReasonIcon = "match" | "mismatch" | "clock" | "source" | "image";

export type EvidenceStance = "supports" | "contradicts" | "related" | "unrelated";

export interface BranchScore {
  score: number;
  status: BranchStatus;
  summary: string;
}

export interface BranchesOutput {
  text: BranchScore;
  image: BranchScore;
  consistency: BranchScore;
  metadata: BranchScore;
  retrieval: BranchScore;
}

export interface ReasonItem {
  id: string;
  icon: ReasonIcon;
  text: string;
  detail?: string | null;
}

export interface EvidenceItemData {
  title: string;
  url: string;
  publisher: string;
  date: string;
  stance: EvidenceStance;
  similarity: number;
}

export interface TokenHighlight {
  token: string;
  weight: number;
  start: number;
  end: number;
}

export interface ImageComparison {
  earlier_url: string;
  source: string;
  first_seen_date: string;
}

export interface ExplanationData {
  token_highlights: TokenHighlight[];
  gradcam_png_base64?: string | null;
  gradcam_alt?: string | null;
  stale_image_flag: boolean;
  image_compare?: ImageComparison | null;
}

export interface WikipediaNote {
  title: string;
  url: string;
  date: string;
  sentence: string;
  translation: string; // by AI, in `lang`; empty for English or when it failed
  lang: string; // the reader's language when the post was checked
}

export interface VerifyResponse {
  verification_id: string;
  detected_lang: SupportedLang;
  score: number;
  band: VerdictBand;
  insufficient_evidence: boolean;
  branches: BranchesOutput;
  reasons: ReasonItem[];
  evidence: EvidenceItemData[];
  explanations: ExplanationData;
  image_text?: string | null; // read from the picture, for a post without text
  wikipedia?: WikipediaNote | null; // never part of the score
  model_versions: Record<string, string>;
  latency_ms: number;
  is_stub: boolean;
}

export interface VerifyMeta {
  source_url?: string;
  author?: string;
  claimed_date?: string;
  platform?: string;
  ui_lang?: SupportedLang;
}

export interface HealthResponse {
  status: "ok";
  version: string;
  models_loaded: boolean;
  use_mm_llm: boolean;
}

export type FeedbackLabel = "credible" | "misleading" | "uncertain";

export interface FeedbackRequest {
  verification_id: string;
  user_label: FeedbackLabel;
  note?: string | null;
}

export interface FeedbackResponse {
  feedback_id: string;
  status: "pending";
}
