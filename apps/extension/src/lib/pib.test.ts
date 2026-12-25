import { describe, expect, it } from "vitest";

import { pibLink } from "./pib";

const words = (link: string) => new URL(link).searchParams.get("text");

describe("pibLink", () => {
  it("opens the hotline without text when there is none", () => {
    expect(pibLink("  ")).toBe("https://wa.me/918799711259");
  });

  it("keeps every character that is special in a link", () => {
    const text = "50% off & free? #1 + १००\nनमस्ते";
    expect(words(pibLink(text))).toBe(text);
  });

  it("shortens long posts without cutting an emoji in half", () => {
    expect(Array.from(words(pibLink("😀".repeat(5000))) ?? "")).toHaveLength(600);
    expect(words(pibLink("broken \ud83d emoji"))).toBe("broken  emoji");
  });
});
