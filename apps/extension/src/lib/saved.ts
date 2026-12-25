import type { ExtractedPost } from "../content/extractors";
import type { SupportedLang, VerifyMeta, VerifyResponse } from "../types/api";

/** A finished check, kept because Chrome closes the popup when the user opens a source. */
export interface SavedCheck {
  tabUrl: string;
  text: string;
  meta: VerifyMeta;
  page: ExtractedPost | null;
  imageUrl: string | null;
  imageData: string | null; // the attached image as a data: link
  result: VerifyResponse;
}

const LANGS: SupportedLang[] = ["en", "mr", "hi", "ta", "bn"];

export function loadLanguage(): SupportedLang {
  const saved = globalThis.localStorage?.getItem("uiLang") as SupportedLang | null | undefined;
  return saved && LANGS.includes(saved) ? saved : "en";
}

export function saveLanguage(lang: SupportedLang): void {
  globalThis.localStorage?.setItem("uiLang", lang);
}

// Session storage is in memory only: Chrome forgets it when the browser closes. One check per tab.
function store(): chrome.storage.SessionStorageArea | undefined {
  return typeof chrome === "undefined" ? undefined : chrome.storage?.session;
}

const key = (tabId: number) => `check-${tabId}`;

export async function loadCheck(tabId: number, tabUrl: string): Promise<SavedCheck | null> {
  try {
    const found = (await store()?.get(key(tabId)))?.[key(tabId)] as SavedCheck | undefined;
    return found?.tabUrl === tabUrl ? found : null;
  } catch {
    return null;
  }
}

export async function saveCheck(tabId: number, check: SavedCheck): Promise<void> {
  try {
    await store()?.set({ [key(tabId)]: check });
  } catch {
    // Full (10 MB): drop the checks of other tabs. If it still does not fit, it is not kept.
    await store()?.clear();
    await store()?.set({ [key(tabId)]: check }).catch(() => undefined);
  }
}

export function forgetCheck(tabId: number): void {
  void store()?.remove(key(tabId));
}

export function readAsDataUrl(file: File): Promise<string | null> {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(file);
  });
}

export async function fileFromDataUrl(data: string): Promise<File> {
  const blob = await (await fetch(data)).blob();
  return new File([blob], "image", { type: blob.type });
}
