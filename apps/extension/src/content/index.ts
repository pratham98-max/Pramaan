import { extractFromDocument, type ExtractedPost } from "./extractors";

export type { ExtractedPost };

declare global {
  interface Window {
    __pramaanListenerAttached?: boolean;
  }
}

if (typeof chrome !== "undefined" && chrome.runtime?.onMessage && !window.__pramaanListenerAttached) {
  window.__pramaanListenerAttached = true;
  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message && typeof message === "object" && message.type === "PRAMAAN_EXTRACT_POST") {
      const payload = extractFromDocument(document, window.location.href);
      sendResponse(payload);
    }
    return false;
  });
}
