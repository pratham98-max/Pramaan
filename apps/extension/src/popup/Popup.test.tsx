import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EvidenceItem } from "../components/EvidenceItem";
import { HeatmapOverlay } from "../components/HeatmapOverlay";
import i18n from "../i18n";
import { MOCK_MISLEADING_RESPONSE } from "../lib/mock";
import { Popup } from "./Popup";

describe("Popup Phase 8 full UI", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("en");
  });

  afterEach(() => {
    Reflect.deleteProperty(globalThis, "chrome");
    vi.restoreAllMocks();
  });
  it("renders empty state, loads demo presets, opens feedback sheet, and closes on Esc", () => {
    render(<Popup />);

    expect(screen.getByText("Ready to verify")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Demo: Misleading (MR)"));

    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "24");
    expect(screen.getByText("Likely misleading")).toBeInTheDocument();
    expect(screen.getByText("Key reasons")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Sources" }));
    expect(screen.getByText("Credible sources")).toBeInTheDocument();
    expect(screen.getByText(/Sample Checker A/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Why" }));
    expect(screen.getByText("Branch signals")).toBeInTheDocument();
    expect(screen.getByText("Earlier visual appearance detected")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Result" }));
    fireEvent.click(screen.getByText("Report wrong result"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Submit feedback"));
    expect(screen.getByText("Feedback queued for review. Thank you.")).toBeInTheDocument();
  });

  it("shows a source without a made-up match percentage or an unknown date", () => {
    const item = { ...MOCK_MISLEADING_RESPONSE.evidence[0], publisher: "BOOM", date: "unknown" };
    const { container } = render(<EvidenceItem item={item} />);
    expect(screen.getByText("BOOM")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/%|unknown/);
  });

  it("loads uncertain demo preset with notice and switches UI language to Marathi", () => {
    render(<Popup />);

    fireEvent.click(screen.getByText("Demo: Uncertain"));
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "50");
    expect(
      screen.getByText("We couldn't find reliable sources on this yet. Treat with caution.")
    ).toBeInTheDocument();

    const select = screen.getByLabelText("Interface language");
    fireEvent.change(select, { target: { value: "mr" } });
    expect(screen.getByText("मुख्य कारणे")).toBeInTheDocument();
  });

  it("toggles HeatmapOverlay original view", () => {
    render(
      <HeatmapOverlay
        originalUrl="data:image/png;base64,iVBORw0KGgo="
        overlayBase64="iVBORw0KGgo="
        altText="Attention concentrated in upper-left"
      />
    );

    expect(screen.getByText("Attention concentrated in upper-left")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Show original"));
    expect(screen.getByText("Show heatmap")).toBeInTheDocument();
  });

  it("auto-injects content script, fetches article + image_url, and verifies on popup open", async () => {
    let injected = false;
    const executeScript = vi.fn(async () => {
      injected = true;
      return [];
    });
    const sendMessage = vi.fn(
      (_tabId: number, _msg: unknown, callback: (resp?: unknown) => void) => {
        if (!injected) {
          mockChrome.runtime.lastError = { message: "No listener" };
          callback(undefined);
          mockChrome.runtime.lastError = undefined;
          return;
        }
        callback({
          text: "Breaking flood alert reported near Pune highway bridge today.",
          imageUrls: ["https://news.example/hero.jpg"],
          meta: { source_url: "https://news.example/pune", platform: "web" },
        });
      }
    );
    const mockChrome = {
      runtime: { lastError: undefined as { message: string } | undefined },
      tabs: {
        query: vi.fn((_q: unknown, cb: (tabs: Array<{ id: number; url: string }>) => void) =>
          cb([{ id: 7, url: "https://news.example/pune" }])
        ),
        sendMessage,
      },
      scripting: { executeScript },
    };
    Object.defineProperty(globalThis, "chrome", { value: mockChrome, configurable: true });

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : "";
      if (url === "https://news.example/hero.jpg") {
        throw new TypeError("CORS blocked in browser");
      }
      return new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    render(<Popup />);

    await waitFor(() => {
      expect(executeScript).toHaveBeenCalledTimes(1);
      expect(screen.getByText("Likely misleading")).toBeInTheDocument();
    });

    const verifyCall = fetchSpy.mock.calls.find(([u]) => String(u).includes("/v1/verify"));
    expect(verifyCall).toBeDefined();
    const body = verifyCall?.[1]?.body;
    expect(body).toBeInstanceOf(FormData);
    expect((body as FormData).get("image_url")).toBe("https://news.example/hero.jpg");
  });

  it("sends the optional post date with a manual check", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    render(<Popup />);
    fireEvent.change(screen.getByLabelText("Post caption or claim"), {
      target: { value: "Flood in Pune today" },
    });
    fireEvent.change(screen.getByLabelText("Post date (optional)"), {
      target: { value: "2026-12-15" },
    });
    fireEvent.click(screen.getByText("Verify post"));
    await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
    const body = fetchSpy.mock.calls[0]?.[1]?.body as FormData;
    expect(JSON.parse(String(body.get("meta"))).claimed_date).toBe("2026-12-15");
  });

  describe("while a check is running", () => {
    let finish: () => void;

    beforeEach(() => {
      vi.spyOn(globalThis, "fetch").mockImplementation(
        (_url, init) =>
          new Promise((resolve, reject) => {
            finish = () => resolve(new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE)));
            init?.signal?.addEventListener("abort", () =>
              reject(new DOMException("aborted", "AbortError"))
            );
          })
      );
      render(<Popup />);
      fireEvent.change(screen.getByLabelText("Post caption or claim"), {
        target: { value: "Flood in Pune today" },
      });
      fireEvent.click(screen.getByText("Verify post"));
    });

    const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));

    it("returns to the empty view on cancel, not to an error", async () => {
      fireEvent.click(screen.getByText("Cancel"));
      await settle();
      expect(screen.getByText("Ready to verify")).toBeInTheDocument();
      expect(screen.queryByText("Preview mock result")).not.toBeInTheDocument();
    });

    it("keeps a demo preset chosen meanwhile", async () => {
      fireEvent.click(screen.getByText("Demo: Uncertain"));
      finish();
      await settle();
      expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "50");
    });
  });

  it("does not carry a feedback note over to the next result", () => {
    render(<Popup />);
    fireEvent.click(screen.getByText("Demo: Misleading (MR)"));
    fireEvent.click(screen.getByText("Report wrong result"));
    const note = () => within(screen.getByRole("dialog")).getByRole("textbox");
    fireEvent.change(note(), { target: { value: "about the first post" } });
    fireEvent.click(screen.getByText("Submit feedback"));

    fireEvent.click(screen.getByText("Demo: Uncertain"));
    fireEvent.click(screen.getByText("Report wrong result"));
    expect(note()).toHaveValue("");
  });

  it("drops a page read that finishes after the user started their own check", async () => {
    let reply: (post: unknown) => void = () => undefined;
    const chromeMock = {
      runtime: {},
      tabs: {
        query: (_q: unknown, cb: (tabs: unknown[]) => void) =>
          cb([{ id: 7, url: "https://news.example/a" }]),
        sendMessage: (_id: number, _msg: unknown, cb: (post: unknown) => void) => {
          reply = cb;
        },
      },
    };
    Object.defineProperty(globalThis, "chrome", { value: chromeMock, configurable: true });
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE)));
    render(<Popup />);
    await act(async () => undefined);
    const input = screen.getByLabelText("Post caption or claim");
    fireEvent.change(input, { target: { value: "My own claim about Pune" } });
    fireEvent.click(screen.getByText("Verify post"));
    await act(async () => reply({ text: "Text from the page, long enough", imageUrls: [], meta: {} }));
    expect(input).toHaveValue("My own claim about Pune");
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
});
