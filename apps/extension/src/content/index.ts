/** Pramaan content script (Phase 0 shell — DOM extraction added in Phase 8). */

export interface ExtractedPost {
  text: string;
  imageUrls: string[];
  sourceUrl: string;
}

export function extractPlaceholderPost(): ExtractedPost {
  return {
    text: document.title || "",
    imageUrls: [],
    sourceUrl: window.location.origin,
  };
}
