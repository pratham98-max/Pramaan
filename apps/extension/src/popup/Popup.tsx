import { Flag, FileText, Moon, Pencil, Search, Sun } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { AskPib } from "../components/AskPib";
import { BranchBreakdown } from "../components/BranchBreakdown";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { Dropzone } from "../components/Dropzone";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { EvidenceItem } from "../components/EvidenceItem";
import { FactCheckers } from "../components/FactCheckers";
import { FeedbackSheet } from "../components/FeedbackSheet";
import { HeatmapOverlay } from "../components/HeatmapOverlay";
import { ImageCompare } from "../components/ImageCompare";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { ReasonList } from "../components/ReasonList";
import { ScoreGauge } from "../components/ScoreGauge";
import { Skeleton } from "../components/Skeleton";
import { Tabs, type TabOption } from "../components/Tabs";
import { TextHighlight } from "../components/TextHighlight";
import { Toast } from "../components/Toast";
import { VerdictBadge } from "../components/VerdictBadge";
import { WikipediaCard } from "../components/WikipediaCard";
import type { ExtractedPost } from "../content/extractors";
import { ApiError, type ApiErrorKind, submitFeedback, verifyPost } from "../lib/api";
import { EXAMPLES } from "../lib/examples";
import {
  fileFromDataUrl,
  forgetCheck,
  loadCheck,
  loadLanguage,
  readAsDataUrl,
  type SavedCheck,
  saveCheck,
  saveLanguage,
} from "../lib/saved";
import { decidingChecks, uncertainNotice } from "../lib/verdict";
import type { FeedbackLabel, SupportedLang, VerifyMeta, VerifyResponse } from "../types/api";

type ViewState = "empty" | "loading" | "result" | "error";
type ResultTab = "result" | "why" | "sources";

const MAX_AUTO_IMAGE_BYTES = 5 * 1024 * 1024;
const PAGE_IMAGE_MS = 8_000;
// A check takes 5 to 10 s. The server finishes and keeps a slow one, so trying again is quick.
const CHECK_MS = 60_000;
// With these reasons no search was made, so "no sources were found" would mislead.
const NOTHING_SEARCHED = new Set(["no_text_in_image", "image_text_not_read"]);
const ALLOWED_IMAGE_MIME_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);

async function tryLoadImageFromUrl(imageUrl: string): Promise<File | null> {
  try {
    const resp = await fetch(imageUrl, { mode: "cors", signal: AbortSignal.timeout(PAGE_IMAGE_MS) });
    if (!resp.ok) return null;
    const rawType = (resp.headers.get("content-type") ?? "").split(";")[0].trim().toLowerCase();
    const blob = await resp.blob();
    const mimeType = ALLOWED_IMAGE_MIME_TYPES.has(rawType) ? rawType : blob.type;
    if (!ALLOWED_IMAGE_MIME_TYPES.has(mimeType) || blob.size === 0 || blob.size > MAX_AUTO_IMAGE_BYTES) {
      return null;
    }
    const ext = mimeType === "image/png" ? "png" : mimeType === "image/webp" ? "webp" : "jpg";
    return new File([blob], `page-image.${ext}`, { type: mimeType });
  } catch {
    return null;
  }
}

function sendExtractMessage(tabId: number): Promise<ExtractedPost | null> {
  return new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, { type: "PRAMAAN_EXTRACT_POST" }, (resp?: ExtractedPost) => {
      if (chrome.runtime.lastError || !resp) {
        resolve(null);
        return;
      }
      resolve(resp);
    });
  });
}

async function extractFromActiveTab(tabId: number): Promise<ExtractedPost | null> {
  const existing = await sendExtractMessage(tabId);
  if (existing) return existing;
  if (!chrome.scripting?.executeScript) return null;
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["content.js"],
    });
    return await sendExtractMessage(tabId);
  } catch {
    return null;
  }
}

async function getActiveTab(): Promise<{ id: number; url: string } | null> {
  if (typeof chrome === "undefined" || !chrome.tabs?.query) return null;
  const tabs = await new Promise<chrome.tabs.Tab[]>((resolve) => {
    chrome.tabs.query({ active: true, currentWindow: true }, (found) => resolve(found ?? []));
  });
  return tabs[0]?.id === undefined ? null : { id: tabs[0].id, url: tabs[0].url ?? "" };
}

function formatImageHostLabel(url: string | null): string | null {
  if (!url) return null;
  try {
    return new URL(url).hostname;
  } catch {
    return null;
  }
}

export function Popup() {
  const { t, i18n } = useTranslation();

  const [theme, setTheme] = useState<"light" | "dark">(() => {
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  });
  const [uiLang, setUiLang] = useState<SupportedLang>(loadLanguage);
  const [postText, setPostText] = useState<string>("");
  const [postMeta, setPostMeta] = useState<VerifyMeta>({ platform: "manual" });
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState<string | null>(null);
  const [extractedImageUrl, setExtractedImageUrl] = useState<string | null>(null);
  const [viewState, setViewState] = useState<ViewState>("empty");
  const [activeTab, setActiveTab] = useState<ResultTab>("result");
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [errorKind, setErrorKind] = useState<ApiErrorKind>("unknown");
  const [feedbackOpen, setFeedbackOpen] = useState<boolean>(false);
  const [feedbackSubmitting, setFeedbackSubmitting] = useState<boolean>(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const readRef = useRef(0); // counts page reads, so only the newest one is shown
  const pageRef = useRef<ExtractedPost | null>(null); // the page the text came from, if any
  // The page's picture was checked on its own, so words typed later correct what was read from it.
  const pictureCheckedRef = useRef(false);
  const tabRef = useRef<{ id: number; url: string } | null>(null); // the tab the popup is open on
  const outcomeRef = useRef<HTMLDivElement | null>(null);
  const feedbackTriggerRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("lang", uiLang);
    void i18n.changeLanguage(uiLang);
    saveLanguage(uiLang);
  }, [uiLang, i18n]);

  useEffect(() => {
    return () => {
      if (imagePreviewUrl) {
        URL.revokeObjectURL(imagePreviewUrl);
      }
    };
  }, [imagePreviewUrl]);

  // The text, or the part of it that is left, was read from the page.
  const isPageText = (value: string) =>
    Boolean(value.trim() && pageRef.current?.text.includes(value.trim()));

  const handleSelectImage = (file: File | null) => {
    discardResult();
    pictureCheckedRef.current = false;
    if (!isPageText(postText)) leavePage(); // nothing of the page is left without its picture
    setImageFile(file);
    setImagePreviewUrl(file ? URL.createObjectURL(file) : null);
    setExtractedImageUrl(null);
  };

  // Replaces the current request, so a slower one can see it is no longer wanted.
  const startNewRequest = () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    return controller;
  };

  // A verdict belongs to the exact post it was made for, so any change to the post removes it.
  // The form fills the popup, so without this the verdict appears below the fold.
  useEffect(() => {
    if (viewState !== "empty") outcomeRef.current?.scrollIntoView?.({ block: "start" });
  }, [viewState]);

  const discardResult = () => {
    if (tabRef.current) forgetCheck(tabRef.current.id);
    setResult(null);
    setViewState("empty");
    return startNewRequest();
  };

  // Forgets the read page's link, author, date and image, but not what the user added.
  const leavePage = () => {
    const page = pageRef.current;
    if (!page) return;
    pageRef.current = null;
    pictureCheckedRef.current = false;
    setPostMeta(({ claimed_date }) => ({
      platform: "manual",
      claimed_date: claimed_date === page.meta.claimed_date ? undefined : claimed_date,
    }));
    if (extractedImageUrl) {
      setImageFile(null);
      setImagePreviewUrl(null);
      setExtractedImageUrl(null);
    }
  };

  const handleTextChange = (value: string) => {
    discardResult();
    setPostText(value);
    // Shortening the page's text, even to nothing to check only its picture, is still that page.
    if (!pageRef.current || isPageText(value) || (!value.trim() && extractedImageUrl)) return;
    if (!value.trim() || !pictureCheckedRef.current) return leavePage(); // the user's own post
    // Words typed for the picture keep it and its date, which can be seen, but not the hidden link.
    setPostMeta(({ claimed_date }) => ({ platform: "manual", claimed_date }));
  };

  // Puts the words read from the picture in the text box, ready to be corrected.
  const handleCorrectWords = (words: string) => {
    handleTextChange(words);
    document.getElementById("post-input")?.focus();
  };

  const handleVerify = async () => {
    const candidate = postText.trim();
    if (!canVerify) return;
    if (!candidate) pictureCheckedRef.current = true;

    const controller = startNewRequest();
    const timer = setTimeout(() => controller.abort(), CHECK_MS);

    setViewState("loading");
    setActiveTab("result");

    try {
      const response = await verifyPost({
        text: candidate,
        image: imageFile,
        imageUrl: extractedImageUrl,
        meta: { ...postMeta, ui_lang: uiLang },
        signal: controller.signal,
      });
      if (abortRef.current !== controller) return;
      setResult(response);
      setViewState("result");
      const tab = tabRef.current;
      if (!tab) return;
      const imageData = imageFile ? await readAsDataUrl(imageFile) : null;
      if (abortRef.current !== controller) return; // changed while the image was read
      await saveCheck(tab.id, {
        tabUrl: tab.url,
        text: postText,
        meta: postMeta,
        page: pageRef.current,
        imageUrl: extractedImageUrl,
        imageData,
        result: response,
      });
    } catch (err) {
      if (abortRef.current !== controller) return;
      if (err instanceof ApiError) {
        setErrorKind(err.kind);
      } else {
        setErrorKind("unknown");
      }
      setViewState("error");
    } finally {
      clearTimeout(timer);
    }
  };

  // Only fills in the form. Nothing leaves the browser until the user presses Verify.
  const readCurrentPage = async (onOpen: boolean) => {
    const unavailable = () => {
      if (!onOpen) setToastMsg(t("extract.unavailableToast"));
    };
    // Not startNewRequest(): a page that cannot be read must not stop a running check.
    const requestAtStart = abortRef.current;
    const read = ++readRef.current;
    const tab = await getActiveTab();
    tabRef.current = tab;
    if (tab && onOpen) {
      const saved = await loadCheck(tab.id, tab.url);
      if (readRef.current !== read || abortRef.current !== requestAtStart) return;
      if (saved) return void (await restoreCheck(saved));
    }
    if (!tab || !/^https?:\/\//i.test(tab.url)) return unavailable();

    const resp = await extractFromActiveTab(tab.id);
    if (readRef.current !== read || abortRef.current !== requestAtStart) return;
    if (!resp?.text?.trim() && !resp?.imageUrls?.length) return unavailable();

    const request = discardResult();
    pageRef.current = resp;
    pictureCheckedRef.current = false;
    setPostText(resp.text);
    setPostMeta(resp.meta);
    setImageFile(null);
    setImagePreviewUrl(null);

    const primaryImageUrl = resp.imageUrls?.[0] ?? null;
    setExtractedImageUrl(primaryImageUrl);
    if (!onOpen) setToastMsg(t("extract.loadedToast"));
    if (primaryImageUrl) {
      const loadedFile = await tryLoadImageFromUrl(primaryImageUrl);
      if (readRef.current !== read || abortRef.current !== request) return;
      if (loadedFile) {
        setImageFile(loadedFile);
        setImagePreviewUrl(URL.createObjectURL(loadedFile));
      }
    }
  };

  const restoreCheck = async (saved: SavedCheck) => {
    pageRef.current = saved.page;
    pictureCheckedRef.current = !isPageText(saved.text);
    setPostText(saved.text);
    setPostMeta(saved.meta);
    setExtractedImageUrl(saved.imageUrl);
    setResult(saved.result);
    setViewState("result");
    if (!saved.imageData) return;
    const request = abortRef.current;
    const file = await fileFromDataUrl(saved.imageData);
    if (abortRef.current !== request) return; // the user has changed the post meanwhile
    setImageFile(file);
    setImagePreviewUrl(URL.createObjectURL(file));
  };

  const autoReadRef = useRef(readCurrentPage);
  autoReadRef.current = readCurrentPage;

  useEffect(() => {
    void autoReadRef.current(true);
  }, []);

  const handleCancel = () => {
    startNewRequest();
    setViewState(result ? "result" : "empty");
  };

  // Only fills in the form, like a page: the user presses Verify for a real check.
  const handleLoadExample = (text: string) => {
    discardResult();
    pageRef.current = null;
    setPostMeta({ platform: "manual" });
    setImageFile(null);
    setImagePreviewUrl(null);
    setExtractedImageUrl(null);
    setPostText(text);
  };

  const handleCloseFeedback = () => {
    setFeedbackOpen(false);
    feedbackTriggerRef.current?.focus();
  };

  const handleSubmitFeedback = async (label: FeedbackLabel, note: string) => {
    if (!result) return;
    if (result.is_stub) {
      setFeedbackOpen(false);
      setToastMsg(t("feedback.successToast"));
      feedbackTriggerRef.current?.focus();
      return;
    }

    setFeedbackSubmitting(true);
    try {
      await submitFeedback({
        verification_id: result.verification_id,
        user_label: label,
        note: note.trim() || null,
      });
      setFeedbackOpen(false);
      setToastMsg(t("feedback.successToast"));
      feedbackTriggerRef.current?.focus();
    } catch {
      setToastMsg(t("feedback.errorToast"));
    } finally {
      setFeedbackSubmitting(false);
    }
  };

  const hasImage = Boolean(imageFile || extractedImageUrl);
  const canVerify = Boolean(postText.trim()) || hasImage;
  const checkedText = result?.image_text ?? postText.trim();
  const checks = result ? decidingChecks(result) : [];

  const tabs: Array<TabOption<ResultTab>> = [
    { id: "result", label: t("tabs.result") },
    { id: "why", label: t("tabs.why") },
    { id: "sources", label: t("tabs.sources") },
  ];

  return (
    <div
      style={{ backgroundColor: "var(--color-bg)", color: "var(--color-text)" }}
      className="flex min-h-[600px] w-full min-w-[360px] max-w-[400px] flex-col"
    >
      {/* Fixed Header */}
      <header
        style={{
          backgroundColor: "var(--color-surface)",
          borderColor: "var(--color-border)",
          padding: "var(--space-3) var(--space-4)",
        }}
        className="flex items-center justify-between border-b"
      >
        <div className="flex flex-col">
          <h1
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "var(--text-h1-size)",
              lineHeight: "var(--text-h1-lh)",
            }}
            className="m-0 font-semibold"
          >
            {t("app.name")}
          </h1>
          <span style={{ color: "var(--color-text-muted)" }} className="text-xs">
            {t("app.tagline")}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <LanguageSwitcher value={uiLang} onChange={setUiLang} />
          <button
            type="button"
            aria-label={theme === "dark" ? t("header.themeLight") : t("header.themeDark")}
            onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
            style={{
              backgroundColor: "var(--color-surface-2)",
              color: "var(--color-text)",
              borderColor: "var(--color-border)",
              borderRadius: "var(--radius-sm)",
            }}
            className="flex h-8 w-8 cursor-pointer items-center justify-center border"
          >
            {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
          </button>
        </div>
      </header>

      {/* Scrollable Body */}
      <main
        style={{ padding: "var(--space-4)", gap: "var(--space-3)" }}
        className="flex flex-1 flex-col overflow-y-auto"
      >
        <Card>
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <label htmlFor="post-input" className="text-xs font-semibold">
              {t("input.label")}
            </label>
            <button
              type="button"
              onClick={() => void readCurrentPage(false)}
              style={{ color: "var(--color-primary)" }}
              className="inline-flex cursor-pointer items-center gap-1 border-0 bg-transparent p-0 text-xs font-medium underline"
            >
              <FileText size={12} aria-hidden="true" />
              <span>{t("input.readPageBtn")}</span>
            </button>
          </div>
          <textarea
            id="post-input"
            rows={3}
            maxLength={5000}
            value={postText}
            onChange={(e) => handleTextChange(e.target.value)}
            placeholder={t("input.placeholder")}
            style={{
              backgroundColor: "var(--color-bg)",
              color: "var(--color-text)",
              borderColor: "var(--color-border)",
              borderRadius: "var(--radius-sm)",
              padding: "var(--space-3)",
            }}
            className="w-full resize-none border text-sm"
          />

          <label className="mt-2 flex items-center justify-between gap-2 text-xs">
            <span style={{ color: "var(--color-text-muted)" }}>{t("input.dateLabel")}</span>
            <input
              type="date"
              value={(postMeta.claimed_date ?? "").slice(0, 10)}
              onChange={(e) => {
                discardResult();
                setPostMeta((prev) => ({ ...prev, claimed_date: e.target.value || undefined }));
              }}
              style={{
                backgroundColor: "var(--color-bg)",
                color: "var(--color-text)",
                borderColor: "var(--color-border)",
                borderRadius: "var(--radius-sm)",
              }}
              className="border px-2 py-1 text-xs"
            />
          </label>

          <Dropzone
            file={imageFile}
            previewUrl={imagePreviewUrl ?? extractedImageUrl}
            previewLabel={formatImageHostLabel(extractedImageUrl)}
            onSelect={handleSelectImage}
          />

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span style={{ color: "var(--color-text-muted)" }}>
              {t("input.chars", { count: postText.length })}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              {EXAMPLES.map(({ id, text }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => handleLoadExample(text)}
                  style={{ color: "var(--color-primary)" }}
                  className="cursor-pointer border-0 bg-transparent p-0 text-xs font-medium underline"
                >
                  {t(`example.${id}`)}
                </button>
              ))}
            </div>
          </div>
        </Card>

        <div ref={outcomeRef} />
        {viewState === "empty" ? <EmptyState /> : null}

        {viewState === "loading" ? <Skeleton onCancel={handleCancel} /> : null}

        {viewState === "error" ? (
          <ErrorState kind={errorKind} onRetry={() => void handleVerify()} />
        ) : null}

        {viewState === "result" && result ? (
          <div aria-live="polite" className="flex flex-col gap-3">
            <Tabs tabs={tabs} active={activeTab} onChange={setActiveTab} />

            {activeTab === "result" ? (
              <>
                <Card className="flex flex-col items-center gap-3">
                  {result.insufficient_evidence ? (
                    <VerdictBadge band={result.band} />
                  ) : (
                    <ScoreGauge score={result.score} band={result.band} />
                  )}
                  {result.insufficient_evidence ? (
                    <p
                      style={{
                        backgroundColor: "var(--verdict-uncertain-bg)",
                        color: "var(--verdict-uncertain)",
                        borderRadius: "var(--radius-sm)",
                      }}
                      className="m-0 w-full px-3 py-2 text-center text-xs font-medium"
                    >
                      {t(uncertainNotice(result.reasons))}
                    </p>
                  ) : null}
                  {checks.length > 0 ? (
                    <FactCheckers checks={checks} text={checkedText} onCopied={setToastMsg} />
                  ) : null}
                  {result.band === "uncertain" && !result.is_stub ? (
                    <AskPib text={checkedText} hasImage={hasImage} />
                  ) : null}
                  <div
                    style={{ color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
                    className="flex w-full items-center justify-between text-xs"
                  >
                    <span>
                      {checkedText
                        ? t("meta.detectedLang", { lang: result.detected_lang.toUpperCase() })
                        : null}
                    </span>
                    <span>{t("meta.latency", { ms: result.latency_ms })}</span>
                  </div>
                </Card>

                {result.wikipedia ? <WikipediaCard note={result.wikipedia} /> : null}

                {result.image_text ? (
                  <Card>
                    <h2
                      style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                      className="m-0 mb-2 font-semibold"
                    >
                      {t("picture.title")}
                    </h2>
                    <p className="m-0 max-h-32 overflow-y-auto whitespace-pre-line text-sm" tabIndex={0}>
                      {result.image_text}
                    </p>
                    <div className="mt-2 flex justify-end">
                      <Button
                        variant="ghost"
                        size="sm"
                        icon={<Pencil size={13} />}
                        onClick={() => handleCorrectWords(result.image_text ?? "")}
                      >
                        {t("picture.correct")}
                      </Button>
                    </div>
                  </Card>
                ) : null}

                <Card>
                  <h2
                    style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                    className="m-0 mb-2 font-semibold"
                  >
                    {t("result.reasonsTitle")}
                  </h2>
                  <ReasonList reasons={result.reasons} />
                  {result.is_stub ? (
                    <p style={{ color: "var(--color-text-muted)" }} className="m-0 mt-2 text-xs">
                      {t("result.stubNotice")}
                    </p>
                  ) : null}
                  <div className="mt-3 flex justify-end">
                    <Button
                      ref={feedbackTriggerRef}
                      variant="ghost"
                      size="sm"
                      icon={<Flag size={13} />}
                      onClick={() => setFeedbackOpen(true)}
                    >
                      {t("feedback.trigger")}
                    </Button>
                  </div>
                </Card>
              </>
            ) : null}

            {activeTab === "why" ? (
              <>
                <Card>
                  <h2
                    style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                    className="m-0 mb-2 font-semibold"
                  >
                    {t("why.branchesTitle")}
                  </h2>
                  <BranchBreakdown branches={result.branches} />
                </Card>

                {checkedText ? (
                  <Card>
                    <h2
                      style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                      className="m-0 mb-2 font-semibold"
                    >
                      {t("why.highlightsTitle")}
                    </h2>
                    <TextHighlight
                      text={checkedText}
                      highlights={result.explanations.token_highlights}
                    />
                  </Card>
                ) : null}

                {result.explanations.gradcam_png_base64 ? (
                  <Card>
                    <h2
                      style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                      className="m-0 mb-2 font-semibold"
                    >
                      {t("heatmap.title")}
                    </h2>
                    <HeatmapOverlay
                      originalUrl={imagePreviewUrl ?? extractedImageUrl}
                      overlayBase64={result.explanations.gradcam_png_base64}
                      altText={result.explanations.gradcam_alt}
                    />
                  </Card>
                ) : null}

                {result.explanations.image_compare ? (
                  <ImageCompare
                    userImageUrl={imagePreviewUrl ?? extractedImageUrl}
                    comparison={result.explanations.image_compare}
                  />
                ) : null}
              </>
            ) : null}

            {activeTab === "sources" ? (
              <div className="flex flex-col gap-2">
                <h2
                  style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                  className="m-0 font-semibold"
                >
                  {t("sources.title")}
                </h2>
                {result.evidence.length > 0 ? (
                  result.evidence.map((ev) => <EvidenceItem key={ev.url} item={ev} />)
                ) : (
                  <Card>
                    <p style={{ color: "var(--color-text-muted)" }} className="m-0 text-xs">
                      {result.reasons.find(({ id }) => NOTHING_SEARCHED.has(id))?.text ??
                        t("sources.empty")}
                    </p>
                  </Card>
                )}
              </div>
            ) : null}
          </div>
        ) : null}
      </main>

      {/* Sticky Footer */}
      <footer
        style={{
          backgroundColor: "var(--color-surface)",
          borderColor: "var(--color-border)",
          padding: "var(--space-3) var(--space-4)",
        }}
        className="sticky bottom-0 border-t"
      >
        <Button
          variant="primary"
          className="w-full"
          disabled={!canVerify || viewState === "loading"}
          icon={<Search size={16} />}
          onClick={() => void handleVerify()}
        >
          {viewState === "loading" ? t("input.verifyingBtn") : t("input.verifyBtn")}
        </Button>
        <p style={{ color: "var(--color-text-muted)" }} className="m-0 mt-2 text-xs">
          {t("input.privacyNotice")}
        </p>
      </footer>

      <FeedbackSheet
        key={result?.verification_id}
        open={feedbackOpen}
        submitting={feedbackSubmitting}
        onClose={handleCloseFeedback}
        onSubmit={(label, note) => void handleSubmitFeedback(label, note)}
      />

      <Toast message={toastMsg} onDismiss={() => setToastMsg(null)} />
    </div>
  );
}
