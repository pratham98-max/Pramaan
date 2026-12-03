import { Moon, Search, ShieldAlert, Sun } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { BranchBreakdown } from "../components/BranchBreakdown";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { EvidenceItem } from "../components/EvidenceItem";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { ReasonList } from "../components/ReasonList";
import { ScoreGauge } from "../components/ScoreGauge";
import { Skeleton } from "../components/Skeleton";
import { Tabs, type TabOption } from "../components/Tabs";
import { TextHighlight } from "../components/TextHighlight";
import { ApiError, type ApiErrorKind, verifyPost } from "../lib/api";
import { MOCK_MISLEADING_RESPONSE, MOCK_UNCERTAIN_RESPONSE } from "../lib/mock";
import type { SupportedLang, VerifyResponse } from "../types/api";

type ViewState = "empty" | "loading" | "result" | "error";
type ResultTab = "result" | "why" | "sources";

export function Popup() {
  const { t, i18n } = useTranslation();

  const [theme, setTheme] = useState<"light" | "dark">(() => {
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  });
  const [uiLang, setUiLang] = useState<SupportedLang>("en");
  const [postText, setPostText] = useState<string>("");
  const [viewState, setViewState] = useState<ViewState>("empty");
  const [activeTab, setActiveTab] = useState<ResultTab>("result");
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [errorKind, setErrorKind] = useState<ApiErrorKind>("unknown");

  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("lang", uiLang);
    void i18n.changeLanguage(uiLang);
  }, [uiLang, i18n]);

  const handleVerify = async (overrideText?: string) => {
    const candidate = (overrideText ?? postText).trim();
    if (!candidate) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setViewState("loading");
    setActiveTab("result");

    try {
      const response = await verifyPost({
        text: candidate,
        meta: { ui_lang: uiLang, platform: "manual" },
        signal: controller.signal,
      });
      setResult(response);
      setViewState("result");
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorKind(err.kind);
      } else {
        setErrorKind("unknown");
      }
      setViewState("error");
    }
  };

  const handleCancel = () => {
    abortRef.current?.abort();
    setViewState(result ? "result" : "empty");
  };

  const handleLoadMock = (variant: "misleading" | "uncertain" = "misleading") => {
    if (variant === "uncertain") {
      setPostText("Unverified rumour snippet");
      setResult(MOCK_UNCERTAIN_RESPONSE);
    } else {
      setPostText("पुणे येथे आज मोठा flood आला आहे viral video");
      setResult(MOCK_MISLEADING_RESPONSE);
    }
    setActiveTab("result");
    setViewState("result");
  };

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
          <label htmlFor="post-input" className="mb-1.5 block text-xs font-semibold">
            {t("input.label")}
          </label>
          <textarea
            id="post-input"
            rows={3}
            maxLength={5000}
            value={postText}
            onChange={(e) => setPostText(e.target.value)}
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
          <div className="mt-1.5 flex items-center justify-between text-xs">
            <span style={{ color: "var(--color-text-muted)" }}>
              {t("input.chars", { count: postText.length })}
            </span>
            <button
              type="button"
              onClick={() => handleLoadMock("misleading")}
              style={{ color: "var(--color-primary)" }}
              className="cursor-pointer border-0 bg-transparent p-0 text-xs font-medium underline"
            >
              {t("input.loadMockBtn")}
            </button>
          </div>
        </Card>

        {viewState === "empty" ? <EmptyState /> : null}

        {viewState === "loading" ? <Skeleton onCancel={handleCancel} /> : null}

        {viewState === "error" ? (
          <ErrorState
            kind={errorKind}
            onRetry={() => void handleVerify()}
            onUseMock={() => handleLoadMock("misleading")}
          />
        ) : null}

        {viewState === "result" && result ? (
          <div aria-live="polite" className="flex flex-col gap-3">
            <Tabs tabs={tabs} active={activeTab} onChange={setActiveTab} />

            {activeTab === "result" ? (
              <>
                <Card className="flex flex-col items-center gap-3">
                  <ScoreGauge score={result.score} band={result.band} />
                  {result.insufficient_evidence ? (
                    <p
                      style={{
                        backgroundColor: "var(--verdict-uncertain-bg)",
                        color: "var(--verdict-uncertain)",
                        borderRadius: "var(--radius-sm)",
                      }}
                      className="m-0 w-full px-3 py-2 text-center text-xs font-medium"
                    >
                      {t("uncertain.notice")}
                    </p>
                  ) : null}
                  <div
                    style={{ color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
                    className="flex w-full items-center justify-between text-xs"
                  >
                    <span>{t("meta.detectedLang", { lang: result.detected_lang.toUpperCase() })}</span>
                    <span>{t("meta.latency", { ms: result.latency_ms })}</span>
                  </div>
                </Card>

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

                <Card>
                  <h2
                    style={{ fontSize: "var(--text-h2-size)", lineHeight: "var(--text-h2-lh)" }}
                    className="m-0 mb-2 font-semibold"
                  >
                    {t("why.highlightsTitle")}
                  </h2>
                  <TextHighlight
                    text={postText}
                    highlights={result.explanations.token_highlights}
                  />
                </Card>

                {result.explanations.stale_image_flag && result.explanations.image_compare ? (
                  <Card>
                    <div className="flex items-start gap-2">
                      <ShieldAlert
                        size={16}
                        style={{ color: "var(--color-accent)" }}
                        className="mt-0.5 shrink-0"
                        aria-hidden="true"
                      />
                      <div>
                        <h2 className="m-0 text-sm font-semibold">{t("why.staleTitle")}</h2>
                        <p style={{ color: "var(--color-text-muted)" }} className="m-0 mt-1 text-xs">
                          {t("why.staleSource", {
                            source: result.explanations.image_compare.source,
                            date: result.explanations.image_compare.first_seen_date,
                          })}
                        </p>
                      </div>
                    </div>
                  </Card>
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
                      {t("sources.empty")}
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
          disabled={!postText.trim() || viewState === "loading"}
          icon={<Search size={16} />}
          onClick={() => void handleVerify()}
        >
          {viewState === "loading" ? t("input.verifyingBtn") : t("input.verifyBtn")}
        </Button>
      </footer>
    </div>
  );
}
