import { afterEach, expect, it, vi } from "vitest";

import { verifyPost } from "./api";

afterEach(() => vi.unstubAllGlobals());

it("sends the picture's address with the picture, so fact-checks can be found by it", async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response("{}"));
  vi.stubGlobal("fetch", fetchMock);
  const image = new File(["x"], "page-image.png", { type: "image/png" });
  await verifyPost({ text: "post", image, imageUrl: "https://news.example/a.png" });
  const sent = fetchMock.mock.calls[0][1].body as FormData;
  expect(sent.get("image")).toBeInstanceOf(File);
  expect(sent.get("image_url")).toBe("https://news.example/a.png");
});

it("names a rate limit, and leaves out page details the server would refuse", async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 429 }));
  vi.stubGlobal("fetch", fetchMock);
  const meta = { source_url: `https://x.example/${"a".repeat(2048)}`, author: "b".repeat(300) };
  await expect(verifyPost({ text: "post", meta })).rejects.toMatchObject({ kind: "rate_limited" });
  const sent = JSON.parse((fetchMock.mock.calls[0][1].body as FormData).get("meta") as string);
  expect(sent).toEqual({ author: "b".repeat(200) });
});
