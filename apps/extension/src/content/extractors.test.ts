import { describe, expect, it } from "vitest";

import { extractFromDocument } from "./extractors";

describe("content script DOM extractors", () => {
  it("extracts X/Twitter post text, photo, author, and datetime", () => {
    const doc = new DOMParser().parseFromString(
      `<html><body>
        <article>
          <div data-testid="User-Name">PuneNews</div>
          <div data-testid="tweetText">पुणे येथे आज पाऊस झाला आहे.</div>
          <div data-testid="tweetPhoto"><img src="https://pbs.twimg.com/media/abc.jpg" /></div>
          <time datetime="2026-12-01T10:00:00Z">Dec 1</time>
        </article>
      </body></html>`,
      "text/html"
    );

    const extracted = extractFromDocument(doc, "https://x.com/user/status/123");
    expect(extracted.meta.platform).toBe("x");
    expect(extracted.text).toContain("पुणे येथे आज पाऊस झाला आहे.");
    expect(extracted.imageUrls).toEqual(["https://pbs.twimg.com/media/abc.jpg"]);
    expect(extracted.meta.claimed_date).toBe("2026-12-01T10:00:00Z");
  });

  it("reads the opened tweet on a reply page, with its line breaks", () => {
    const tweet = (id: string, text: string, date: string, photo: string) => `<article>
      <div data-testid="User-Name">user${id}</div>
      <a href="/user${id}/status/${id}"><time datetime="${date}"></time></a>
      <div data-testid="tweetText">${text}</div>${photo}</article>`;
    const photo = `<div data-testid="tweetPhoto"><img src="https://pbs.twimg.com/media/b.jpg" /></div>`;
    const doc = new DOMParser().parseFromString(
      tweet("111", "Parent tweet", "2020-01-01", "") + tweet("222", "Opened\n\n  tweet", "2026-12-01", photo),
      "text/html"
    );

    const opened = extractFromDocument(doc, "https://x.com/user222/status/222?s=20");
    expect(opened.text).toBe("Opened\ntweet");
    expect(opened.meta).toMatchObject({ claimed_date: "2026-12-01", author: "user222" });
    expect(opened.imageUrls).toEqual(["https://pbs.twimg.com/media/b.jpg"]);

    const parent = extractFromDocument(doc, "https://x.com/user111/status/111");
    expect(parent.text).toBe("Parent tweet");
    expect(parent.imageUrls).toEqual([]);
  });

  it("extracts Facebook web post message and image", () => {
    const doc = new DOMParser().parseFromString(
      `<html><body>
        <div role="article">
          <div data-ad-preview="message">Old flood video shared again</div>
          <img src="https://scontent.fbcdn.net/photo.jpg" />
        </div>
      </body></html>`,
      "text/html"
    );

    const extracted = extractFromDocument(doc, "https://www.facebook.com/post/456");
    expect(extracted.meta.platform).toBe("facebook");
    expect(extracted.text).toBe("Old flood video shared again");
    expect(extracted.imageUrls).toEqual(["https://scontent.fbcdn.net/photo.jpg"]);
  });

  it("reads a quoting tweet, not the tweet it quotes", () => {
    const doc = new DOMParser().parseFromString(
      `<article>
        <div role="link"><time datetime="2019-01-01"></time>
          <div data-testid="tweetText">Old quoted tweet</div>
          <div data-testid="tweetPhoto"><img src="https://pbs.twimg.com/media/old.jpg" /></div></div>
        <div data-testid="tweetText">My own words</div>
        <a href="/me/status/5"><time datetime="2026-12-20"></time></a>
      </article>`,
      "text/html"
    );
    const post = extractFromDocument(doc, "https://x.com/me/status/5");
    expect(post.text).toBe("My own words");
    expect(post.imageUrls).toEqual([]);
    expect(post.meta.claimed_date).toBe("2026-12-20");
  });

  it("reads a Facebook post without its message box: not the author, not a comment", () => {
    const doc = new DOMParser().parseFromString(
      `<div role="article"><span dir="auto">Asha</span><div dir="auto">Flood in Pune today</div>
        <div role="article"><div dir="auto">A long comment by somebody else entirely</div></div>
      </div>`,
      "text/html"
    );
    expect(extractFromDocument(doc, "https://www.facebook.com/post/1").text).toBe("Flood in Pune today");
  });

  it.each([
    ["https://x.com/user/status/1", `<div data-testid="tweetPhoto"><img src="https://cdn.example/a.jpg" /></div>`],
    [
      "https://www.facebook.com/user/posts/1",
      `<h3><span dir="auto">Asha Kulkarni</span></h3><span dir="auto"><h4>Pune News Group</h4></span>
       <a href="/t"><span dir="auto">24 December at 10:42</span></a>
       <img src="https://cdn.example/a.jpg" /><div role="button"><span dir="auto">Like</span></div>`,
    ],
  ])("gives no text for a post that is only a picture: %s", (url, picture) => {
    const read = (inside: string) =>
      extractFromDocument(
        new DOMParser().parseFromString(
          `<html><head><title>Asha on X</title></head><body><article role="article">${inside}</article></body></html>`,
          "text/html"
        ),
        url
      );
    expect(read(picture)).toMatchObject({ text: "", imageUrls: ["https://cdn.example/a.jpg"] });
    expect(read("").text).toBe("Asha on X");
  });

  it.each([
    "https://l.facebook.com/l.php?u=x",
    "https://lm.facebook.com/l.php?u=x",
    "https://ndtv.com/a?fbclid=x",
  ])("reads the headline of a news link shared on Facebook without own words: %s", (href) => {
    const doc = new DOMParser().parseFromString(
      `<div role="article"><h3><span dir="auto">Asha Kulkarni</span></h3>
        <a href="${href}"><img src="https://cdn.example/a.jpg" />
          <span dir="auto">ndtv.com</span><span dir="auto">RBI bans old 500 rupee notes</span></a>
      </div>`,
      "text/html"
    );
    expect(extractFromDocument(doc, "https://www.facebook.com/a/posts/1").text).toBe(
      "RBI bans old 500 rupee notes"
    );
  });

  it("extracts generic OpenGraph article metadata", () => {
    const doc = new DOMParser().parseFromString(
      `<html><head>
        <meta property="og:title" content="Official Metro Notice" />
        <meta property="og:description" content="Sunday schedule updated." />
        <meta property="og:image" content="https://news.example/img.png" />
        <meta property="article:published_time" content="2026-11-28" />
      </head><body></body></html>`,
      "text/html"
    );

    const extracted = extractFromDocument(doc, "https://news.example/article");
    expect(extracted.meta.platform).toBe("web");
    expect(extracted.text).toBe("Official Metro Notice. Sunday schedule updated.");
    expect(extracted.imageUrls).toEqual(["https://news.example/img.png"]);
  });

  it("extracts article paragraphs and resolves relative hero image while filtering logos", () => {
    const doc = new DOMParser().parseFromString(
      `<html><head><title>City Flood Update</title></head><body>
        <article>
          <h1>City Flood Update</h1>
          <img src="/assets/site-logo.png" />
          <img src="/uploads/flood-photo.jpg" />
          <p>Heavy monsoon rainfall disrupted suburban rail services across Mumbai on Tuesday morning.</p>
        </article>
      </body></html>`,
      "text/html"
    );

    const extracted = extractFromDocument(doc, "https://dailynews.example/mumbai-rain");
    expect(extracted.text).toContain("City Flood Update.");
    expect(extracted.text).toContain("Heavy monsoon rainfall disrupted suburban rail services");
    expect(extracted.imageUrls).toEqual(["https://dailynews.example/uploads/flood-photo.jpg"]);
  });
});
