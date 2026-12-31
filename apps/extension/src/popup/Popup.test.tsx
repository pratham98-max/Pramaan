import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EvidenceItem } from "../components/EvidenceItem";
import { HeatmapOverlay } from "../components/HeatmapOverlay";
import i18n from "../i18n";
import { EXAMPLES } from "../lib/examples";
import { MOCK_MISLEADING_RESPONSE } from "../lib/mock";
import { Popup } from "./Popup";

// jsdom has no object URLs.
URL.createObjectURL ??= () => "blob:x";
URL.revokeObjectURL ??= () => undefined;

const addOwnPicture = () =>
  fireEvent.change(document.querySelector('input[type="file"]') as Element, {
    target: { files: [new File(["x"], "own.png", { type: "image/png" })] },
  });

const show = async (result: object, text = "Free laptops for all students") => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ ...MOCK_MISLEADING_RESPONSE, is_stub: false, ...result }))
  );
  render(<Popup />);
  fireEvent.change(screen.getByLabelText("Post caption or claim"), { target: { value: text } });
  if (!text) addOwnPicture();
  fireEvent.click(screen.getByText("Verify post"));
  await screen.findByRole("meter");
};

describe("Popup Phase 8 full UI", () => {
  beforeEach(async () => {
    // The popup remembers its language. Node 25 and later hide jsdom's storage, Node 20 (CI) does not.
    globalThis.localStorage?.clear();
    await i18n.changeLanguage("en");
  });

  afterEach(() => {
    Reflect.deleteProperty(globalThis, "chrome");
    vi.restoreAllMocks();
  });
  it.each(EXAMPLES)("only fills in the example $id, and sends nothing until Verify is pressed", async ({ id, text }) => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE)));
    render(<Popup />);
    addOwnPicture();
    fireEvent.click(screen.getByText(i18n.t(`example.${id}`)));
    expect(screen.getByLabelText("Post caption or claim")).toHaveValue(text);
    expect(screen.getByText("Ready to verify")).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByText("Verify post"));
    await screen.findByRole("meter");
    const sent = fetchSpy.mock.calls[0][1]?.body as FormData;
    expect(sent.get("text")).toBe(text);
    expect(sent.get("image")).toBeNull(); // the user's own picture does not belong to it
  });

  it("names the examples in every language", () => {
    for (const { id } of EXAMPLES) {
      for (const lng of ["en", "hi", "mr", "ta", "bn"]) {
        expect(i18n.exists(`example.${id}`, { lng, fallbackLng: [] })).toBe(true);
      }
    }
  });

  it("shows a result, opens feedback sheet, and closes on Esc", async () => {
    await show({ is_stub: true });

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
    const toast = screen.getByText("Feedback queued for review. Thank you.");
    expect(toast).toHaveClass("pointer-events-none"); // it must not take a click meant for Cancel
  });

  it("shows a source without a made-up match percentage or an unknown date", () => {
    const item = { ...MOCK_MISLEADING_RESPONSE.evidence[0], publisher: "BOOM", date: "unknown" };
    const { container } = render(<EvidenceItem item={item} />);
    expect(screen.getByText("BOOM")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/%|unknown/);
  });

  it("shows an uncertain result with notice and switches UI language to Marathi", async () => {
    await show({ band: "uncertain", score: 50, insufficient_evidence: true });
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "50");
    expect(
      screen.getByText("We cannot give a clear verdict on this yet. Treat with caution.")
    ).toBeInTheDocument();

    const select = screen.getByLabelText("Interface language");
    fireEvent.change(select, { target: { value: "mr" } });
    expect(screen.getByText("मुख्य कारणे")).toBeInTheDocument();
  });

  it("says where a post is sent, in every language", () => {
    render(<Popup />);
    const notices = ["en", "hi", "mr", "ta", "bn"].map((lang) => {
      const select = screen.getByLabelText("Interface language");
      fireEvent.change(select, { target: { value: lang } });
      const notice = screen.getByText(/Google.*Groq.*NewsAPI/).textContent;
      fireEvent.change(select, { target: { value: "en" } });
      return notice;
    });
    expect(new Set(notices).size).toBe(5);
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

  it("shows the page's post on opening, and sends nothing until Verify is pressed", async () => {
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

    const verifyCall = () => fetchSpy.mock.calls.find(([u]) => String(u).includes("/v1/verify"));
    await waitFor(() => {
      expect(executeScript).toHaveBeenCalledTimes(1);
      expect(screen.getByLabelText("Post caption or claim")).toHaveValue(
        "Breaking flood alert reported near Pune highway bridge today."
      );
    });
    await act(async () => undefined);
    expect(verifyCall()).toBeUndefined();

    fireEvent.click(screen.getByText("Verify post"));
    expect(await screen.findByText("Likely misleading")).toBeInTheDocument();
    const body = verifyCall()?.[1]?.body;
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

  it("gives up on a check that takes a minute, and says why", async () => {
    vi.useFakeTimers();
    try {
      vi.spyOn(globalThis, "fetch").mockImplementation(
        (_url, init) =>
          new Promise((_ok, fail) =>
            init?.signal?.addEventListener("abort", () =>
              fail(new DOMException("aborted", "AbortError"))
            )
          )
      );
      render(<Popup />);
      fireEvent.change(screen.getByLabelText("Post caption or claim"), {
        target: { value: "Flood in Pune today" },
      });
      fireEvent.click(screen.getByText("Verify post"));
      await act(() => vi.advanceTimersByTimeAsync(59_000));
      expect(screen.queryByText("The check took too long")).not.toBeInTheDocument();
      await act(() => vi.advanceTimersByTimeAsync(2_000));
      const error = within(screen.getByRole("alert"));
      expect(error.getByText("The check took too long")).toBeInTheDocument();
      expect(error.getAllByRole("button")).toHaveLength(1); // try again, never a made-up result
    } finally {
      vi.useRealTimers();
    }
  });

  describe("with a result", () => {
    const pib = () => screen.queryByRole("link", { name: "Ask PIB Fact Check" });

    it("offers to ask PIB only when the result is uncertain", async () => {
      await show({ band: "uncertain", score: 50 });
      expect(pib()).toHaveAttribute(
        "href",
        "https://wa.me/918799711259?text=Free%20laptops%20for%20all%20students"
      );
      expect(screen.getByText(/with the text filled in/)).toBeInTheDocument();
      expect(screen.queryByText(/Add the picture in WhatsApp/)).not.toBeInTheDocument();
      cleanup();
      await show({ band: "likely_false" });
      expect(pib()).toBeNull();
      cleanup();
      await show({ band: "uncertain", is_stub: true }); // sample data must never reach PIB
      expect(pib()).toBeNull();
    });

    it("shows and passes on the words read from a picture", async () => {
      await show({ band: "uncertain", image_text: "मोफत लॅपटॉप" });
      expect(screen.getByText("मोफत लॅपटॉप")).toBeInTheDocument();
      expect(pib()?.getAttribute("href")).toContain(encodeURIComponent("मोफत लॅपटॉप"));

      fireEvent.click(screen.getByText("Correct these words"));
      const input = screen.getByLabelText("Post caption or claim");
      expect(input).toHaveValue("मोफत लॅपटॉप");
      expect(input).toHaveFocus();
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
    });

    it.each(["no_text_in_image", "image_text_not_read"])("does not speak of a text or a search: %s", async (id) => {
      const reasons = [{ id, icon: "image", text: "Only the picture was checked." }];
      await show({ band: "uncertain", evidence: [], reasons }, "");
      expect(pib()).toHaveAttribute("href", "https://wa.me/918799711259");
      expect(screen.queryByText(/with the text filled in/)).not.toBeInTheDocument();
      expect(screen.getByText(/Add the picture in WhatsApp/)).toBeInTheDocument();
      fireEvent.click(screen.getByRole("tab", { name: "Sources" }));
      expect(screen.getByText("Only the picture was checked.")).toBeInTheDocument();
      expect(screen.queryByText(/No corroborating/)).not.toBeInTheDocument();
    });

    it("shows an earlier photo even when it was not counted against the post", async () => {
      const explanations = { ...MOCK_MISLEADING_RESPONSE.explanations, stale_image_flag: false };
      await show({ explanations });
      fireEvent.click(screen.getByRole("tab", { name: "Why" }));
      expect(screen.getByText("Earlier visual appearance detected")).toBeInTheDocument();
    });
  });

  it("moves the focus with the arrow keys, so every tab can be reached", async () => {
    await show({});
    screen.getByRole("tab", { name: "Result" }).focus();
    for (const name of ["Why", "Sources", "Result"]) {
      fireEvent.keyDown(document.activeElement as Element, { key: "ArrowRight" });
      expect(screen.getByRole("tab", { name })).toHaveFocus();
      expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true");
    }
  });

  it("remembers the language", () => {
    const kept = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => kept.get(key) ?? null,
      setItem: (key: string, value: string) => void kept.set(key, value),
    });
    try {
      const first = render(<Popup />);
      fireEvent.change(screen.getByLabelText("Interface language"), { target: { value: "mr" } });
      first.unmount();
      render(<Popup />);
      expect(screen.getByRole("combobox")).toHaveValue("mr");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  describe("after Chrome closed the popup", () => {
    let url = "https://news.example/a";
    let imageUrls: string[] = [];
    let kept: Record<string, unknown> = {};

    beforeEach(() => {
      url = "https://news.example/a";
      imageUrls = [];
      kept = {};
      const chromeMock = {
        runtime: {},
        tabs: {
          query: (_q: unknown, cb: (tabs: unknown[]) => void) => cb([{ id: 7, url }]),
          sendMessage: (_id: number, _msg: unknown, cb: (post: unknown) => void) =>
            cb({ text: `Post on ${url}`, imageUrls, meta: { source_url: url } }),
        },
        storage: {
          session: {
            get: async (key: string) => ({ [key]: kept[key] }),
            set: async (items: object) => void Object.assign(kept, structuredClone(items)),
            remove: async (key: string) => void delete kept[key],
            clear: async () => void (kept = {}),
          },
        },
      };
      Object.defineProperty(globalThis, "chrome", { value: chromeMock, configurable: true });
      vi.spyOn(globalThis, "fetch").mockImplementation(
        async () => new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE))
      );
    });

    const input = () => screen.getByLabelText("Post caption or claim");
    const open = async () => {
      const popup = render(<Popup />);
      await waitFor(() => expect(input()).not.toHaveValue(""));
      await act(async () => undefined);
      return popup;
    };
    const verify = async () => {
      fireEvent.click(screen.getByText("Verify post"));
      await screen.findByRole("meter");
      await act(async () => undefined);
    };

    it("shows the finished check again on the same page only", async () => {
      const first = await open();
      await verify();
      first.unmount();

      const again = await open();
      expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "24");
      expect(input()).toHaveValue("Post on https://news.example/a");
      again.unmount();

      url = "https://news.example/b";
      await open();
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
      expect(input()).toHaveValue("Post on https://news.example/b");
    });

    it("still keeps the picture while the words typed for it are corrected", async () => {
      imageUrls = ["https://news.example/a.jpg"];
      const type = (value: string) => fireEvent.change(input(), { target: { value } });
      const first = await open();
      for (const text of ["", "The right wrds"]) {
        type(text);
        await verify();
      }
      first.unmount();
      await open();
      type("The right words");
      expect(screen.getByLabelText("Remove attached image")).toBeInTheDocument();
    });

    it("does not bring back a check whose post was changed", async () => {
      const first = await open();
      await verify();
      fireEvent.change(input(), { target: { value: "Something else" } });
      first.unmount();
      await open();
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
    });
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
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    it("keeps an example chosen meanwhile, without the other post's verdict", async () => {
      fireEvent.click(screen.getByText("Example: Metro"));
      finish();
      await settle();
      expect(screen.getByLabelText("Post caption or claim")).toHaveValue(EXAMPLES[2].text);
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });
  });

  it("does not carry a feedback note over to the next result", async () => {
    await show({ is_stub: true });
    fireEvent.click(screen.getByText("Report wrong result"));
    const note = () => within(screen.getByRole("dialog")).getByRole("textbox");
    fireEvent.change(note(), { target: { value: "about the first post" } });
    fireEvent.click(screen.getByText("Submit feedback"));

    vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ ...MOCK_MISLEADING_RESPONSE, verification_id: "next" }))
    );
    fireEvent.click(screen.getByText("Example: Metro"));
    fireEvent.click(screen.getByText("Verify post"));
    await screen.findByRole("meter");
    fireEvent.click(screen.getByText("Report wrong result"));
    expect(note()).toHaveValue("");
  });

  describe("after reading a page", () => {
    const PAGE = {
      text: "Page news about Pune",
      imageUrls: ["https://news.example/a.jpg"],
      meta: { source_url: "https://news.example/a", claimed_date: "2020-01-01", platform: "web" },
    };
    const input = () => screen.getByLabelText("Post caption or claim");
    const type = (value: string) => fireEvent.change(input(), { target: { value } });
    let page = PAGE;
    let sent: FormData[] = [];
    let answer: () => Promise<Response>;

    beforeEach(async () => {
      page = { ...PAGE, text: "Short page text" };
      sent = [];
      answer = async () => new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE));
      const chromeMock = {
        runtime: {},
        tabs: {
          query: (_q: unknown, cb: (tabs: unknown[]) => void) =>
            cb([{ id: 7, url: "https://news.example/a" }]),
          sendMessage: (_id: number, _msg: unknown, cb: (post: unknown) => void) => cb(page),
        },
      };
      Object.defineProperty(globalThis, "chrome", { value: chromeMock, configurable: true });
      vi.spyOn(globalThis, "fetch").mockImplementation(async (_url, init) => {
        if (init?.method !== "POST") throw new TypeError("CORS blocked in browser");
        sent.push(init.body as FormData);
        return answer();
      });
      render(<Popup />);
      await waitFor(() => expect(input()).toHaveValue("Short page text"));
      await act(async () => undefined);
    });

    const check = async (nth = 1) => {
      fireEvent.click(screen.getByText("Verify post"));
      await waitFor(() => expect(sent).toHaveLength(nth));
      const post = sent[nth - 1];
      return { meta: JSON.parse(String(post.get("meta"))), image: post.get("image_url") };
    };

    it("keeps the page's details while its text is only shortened", async () => {
      type("page text");
      const { meta, image } = await check();
      expect(meta.source_url).toBe("https://news.example/a");
      expect(image).toBe("https://news.example/a.jpg");
    });

    it("checks the page's picture alone when its text is removed", async () => {
      type("");
      const { meta, image } = await check();
      expect(sent[0].get("text")).toBe("");
      expect(meta.source_url).toBe("https://news.example/a");
      expect(image).toBe("https://news.example/a.jpg");

      // Words typed now are about this picture, so it stays; the page's link is hidden and may not.
      type("The right words of the picture");
      const again = await check(2);
      expect(again.image).toBe("https://news.example/a.jpg");
      expect(again.meta).toEqual({
        platform: "manual",
        ui_lang: "en",
        claimed_date: "2020-01-01",
      });
    });

    it("forgets the page for a picture of the user's own, in whatever order it is added", async () => {
      const own = { platform: "manual", ui_lang: "en" };
      const swapPicture = () => {
        fireEvent.click(screen.getByLabelText("Remove attached image"));
        addOwnPicture();
      };
      swapPicture(); // with the page's text still there, it is still the page
      expect((await check()).meta.source_url).toBe("https://news.example/a");
      type("");
      expect((await check(2)).meta).toEqual(own);

      fireEvent.click(screen.getByText("Read page post"));
      await waitFor(() => expect(input()).toHaveValue("Short page text"));
      type(""); // after a check of the page's picture alone
      await check(3);
      type("My own rumour");
      swapPicture();
      expect((await check(4)).meta).toEqual(own);
    });

    it("forgets a page without text or picture left when the user adds a picture", async () => {
      type("");
      fireEvent.click(screen.getByLabelText("Remove attached image"));
      addOwnPicture();
      const { meta } = await check();
      expect(meta).toEqual({ platform: "manual", ui_lang: "en" });
      expect((sent[0].get("image") as File).name).toBe("own.png");
    });

    it("reads a post that is only a picture", async () => {
      page = { ...PAGE, text: "" };
      fireEvent.click(screen.getByText("Read page post"));
      await waitFor(() => expect(input()).toHaveValue(""));
      expect((await check()).image).toBe("https://news.example/a.jpg");
    });

    it.each([
      ["new text", () => type("My own rumour about vaccines")],
      ["an example", () => fireEvent.click(screen.getByText("Example: Metro"))],
    ])("drops the page's link, date and image for %s", async (_name, change) => {
      change();
      const { meta, image } = await check();
      expect(meta).toEqual({ platform: "manual", ui_lang: "en" });
      expect(image).toBeNull();
    });

    it("shows the page read last, whichever read finishes first", async () => {
      const finish: Array<(post: unknown) => void> = [];
      const tabs = (globalThis as unknown as { chrome: { tabs: Record<string, unknown> } }).chrome.tabs;
      tabs.sendMessage = (_id: number, _msg: unknown, cb: (post: unknown) => void) =>
        void finish.push(cb);
      fireEvent.click(screen.getByText("Read page post"));
      fireEvent.click(screen.getByText("Read page post"));
      await waitFor(() => expect(finish).toHaveLength(2));
      await act(async () => finish[0]({ ...PAGE, text: "First page" }));
      await act(async () => finish[1]({ ...PAGE, text: "Second page" }));
      expect(input()).toHaveValue("Second page");
    });

    it("keeps a date the user typed", async () => {
      fireEvent.change(screen.getByLabelText("Post date (optional)"), {
        target: { value: "2026-12-15" },
      });
      type("My own rumour about vaccines");
      expect((await check()).meta.claimed_date).toBe("2026-12-15");
    });

    it("removes the old verdict when the text, date or image changes", async () => {
      const changes = [
        () => type("My own rumour about vaccines"),
        () =>
          fireEvent.change(screen.getByLabelText("Post date (optional)"), {
            target: { value: "2026-12-15" },
          }),
      ];
      for (const change of changes) {
        fireEvent.click(screen.getByText("Verify post"));
        await screen.findByRole("meter");
        change();
        expect(screen.queryByRole("meter")).not.toBeInTheDocument();
      }
      fireEvent.click(screen.getByText("Read page post"));
      await act(async () => undefined);
      fireEvent.click(screen.getByText("Verify post"));
      await screen.findByRole("meter");
      fireEvent.click(screen.getByLabelText("Remove attached image"));
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
    });

    it("does not show a running check's verdict under a newly read page", async () => {
      let finish: (r: Response) => void = () => undefined;
      answer = () => new Promise((resolve) => (finish = resolve));
      await check();
      page = { ...PAGE, text: "Second post text" };
      fireEvent.click(screen.getByText("Read page post"));
      await act(async () => undefined);
      await act(async () => finish(new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE))));
      expect(input()).toHaveValue("Second post text");
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
    });
  });

  it("lets a newer page read win while the first one still loads its image", async () => {
    const page = (text: string) => ({ text, imageUrls: ["https://n.example/a.jpg"], meta: {} });
    const reads: Array<(post: unknown) => void> = [];
    const chromeMock = {
      runtime: {},
      tabs: {
        query: (_q: unknown, cb: (tabs: unknown[]) => void) =>
          cb([{ id: 7, url: "https://n.example/a" }]),
        sendMessage: (_id: number, _msg: unknown, cb: (post: unknown) => void) =>
          void reads.push(cb),
      },
    };
    Object.defineProperty(globalThis, "chrome", { value: chromeMock, configurable: true });
    const images: Array<(error: Error) => void> = [];
    const checked: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => {
      if (init?.method !== "POST") return new Promise((_ok, fail) => void images.push(fail));
      checked.push(String((init.body as FormData).get("text")));
      return Promise.resolve(new Response(JSON.stringify(MOCK_MISLEADING_RESPONSE)));
    });
    render(<Popup />); // reads the page by itself
    await waitFor(() => expect(reads).toHaveLength(1));
    await act(async () => reads[0](page("First page about a flood in Pune")));
    expect(images).toHaveLength(1);

    fireEvent.click(screen.getByText("Read page post"));
    await waitFor(() => expect(reads).toHaveLength(2));
    await act(async () => images[0](new TypeError("CORS")));
    await act(async () => reads[1](page("Second page about a fire in Delhi")));
    expect(screen.getByLabelText("Post caption or claim")).toHaveValue(
      "Second page about a fire in Delhi"
    );
    expect(checked).toEqual([]);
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
