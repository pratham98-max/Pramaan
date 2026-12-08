import { extractFromDocument, type ExtractedPost } from "./extractors";

export type { ExtractedPost };

if (typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message && typeof message === "object" && message.type === "PRAMAAN_EXTRACT_POST") {
      const payload = extractFromDocument(document, window.location.href);
      sendResponse(payload);
    }
    return false;
  });
}
