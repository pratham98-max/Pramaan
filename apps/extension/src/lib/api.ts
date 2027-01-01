import type {
  FeedbackRequest,
  FeedbackResponse,
  HealthResponse,
  VerifyMeta,
  VerifyResponse,
} from "../types/api";

const DEFAULT_API_BASE = "http://localhost:8000";

export type ApiErrorKind = "server_down" | "image_too_large" | "unsupported_media" | "timeout" | "rate_limited" | "unknown";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status?: number;

  constructor(kind: ApiErrorKind, message: string, status?: number) {
    super(message);
    this.kind = kind;
    this.status = status;
  }
}

export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE;
}

export async function checkHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const resp = await fetch(`${getApiBaseUrl()}/health`, { signal });
  if (!resp.ok) {
    throw new ApiError("server_down", `Health check failed with ${resp.status}`, resp.status);
  }
  return (await resp.json()) as HealthResponse;
}

export interface VerifyInput {
  text: string;
  image?: File | null;
  imageUrl?: string | null;
  meta?: VerifyMeta;
  signal?: AbortSignal;
}

export async function verifyPost({
  text,
  image,
  imageUrl,
  meta,
  signal,
}: VerifyInput): Promise<VerifyResponse> {
  const form = new FormData();
  form.append("text", text);
  if (image) {
    form.append("image", image);
  }
  if (imageUrl) {
    form.append("image_url", imageUrl); // also with the picture: fact-checks are found by its address
  }
  if (meta) {
    // The server refuses longer values (422), and a cut link would be a wrong link.
    const source_url = (meta.source_url ?? "").length > 2048 ? undefined : meta.source_url;
    form.append("meta", JSON.stringify({ ...meta, source_url, author: meta.author?.slice(0, 200) }));
  }

  let resp: Response;
  try {
    resp = await fetch(`${getApiBaseUrl()}/v1/verify`, {
      method: "POST",
      body: form,
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("timeout", "Verification request cancelled or timed out.");
    }
    throw new ApiError("server_down", "Unable to reach the Pramaan verification server.");
  }

  if (!resp.ok) {
    if (resp.status === 413) {
      throw new ApiError("image_too_large", "Input or image exceeds maximum size limit.", resp.status);
    }
    if (resp.status === 415) {
      throw new ApiError("unsupported_media", "Unsupported image format (use JPEG, PNG, or WebP).", resp.status);
    }
    if (resp.status === 429) {
      throw new ApiError("rate_limited", "Too many requests.", resp.status);
    }
    throw new ApiError("unknown", `Server returned status ${resp.status}.`, resp.status);
  }

  return (await resp.json()) as VerifyResponse;
}

export async function submitFeedback(payload: FeedbackRequest): Promise<FeedbackResponse> {
  const resp = await fetch(`${getApiBaseUrl()}/v1/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    throw new ApiError("unknown", `Feedback submission failed with ${resp.status}.`, resp.status);
  }
  return (await resp.json()) as FeedbackResponse;
}
