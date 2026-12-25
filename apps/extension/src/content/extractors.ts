import type { VerifyMeta } from "../types/api";

export interface ExtractedPost {
  text: string;
  imageUrls: string[];
  meta: VerifyMeta;
}

function cleanText(raw: string | null | undefined): string {
  return (raw ?? "").replace(/\s+/g, " ").trim().slice(0, 5000);
}

// Keeps line breaks: the API reads each line of a post as its own sentence.
function cleanPostText(raw: string | null | undefined): string {
  return (raw ?? "").split("\n").map(cleanText).filter(Boolean).join("\n").slice(0, 5000);
}

function getMetaContent(doc: Document, selector: string): string | undefined {
  const el = doc.querySelector(selector);
  const content = el?.getAttribute("content")?.trim();
  return content || undefined;
}

// textContent joins neighbouring blocks without a space ("newsRBI bans"); innerText is what one
// sees, with its line breaks. It exists only on a page that is shown.
function visibleText(el: Element | null | undefined): string {
  return cleanPostText((el as HTMLElement | null | undefined)?.innerText ?? el?.textContent);
}

// A reply page lists the parent tweets first. The opened tweet is the one whose time links to it.
function findTweet(doc: Document, url: string): { tweet: ParentNode; time: Element | null } {
  const id = /\/status\/(\d+)/.exec(url)?.[1];
  const ownLink = Array.from(doc.querySelectorAll("article a[href]")).find(
    (a) =>
      id !== undefined &&
      a.querySelector("time") !== null &&
      /\/status\/(\d+)/.exec(a.getAttribute("href") ?? "")?.[1] === id
  );
  const tweet = ownLink?.closest("article") ?? doc.querySelector("article") ?? doc;
  return { tweet, time: (ownLink ?? tweet).querySelector("time[datetime]") };
}

// A quoted tweet is a clickable box inside the tweet that quotes it.
function isQuoted(el: Element): boolean {
  return el.closest('div[role="link"]') !== null;
}

export function extractXPost(doc: Document, url: string): ExtractedPost {
  const { tweet, time } = findTweet(doc, url);
  const own = Array.from(tweet.querySelectorAll('[data-testid="tweetText"]')).find((el) => !isQuoted(el));
  const tweetText = cleanPostText(own?.textContent);
  const imgs = Array.from(tweet.querySelectorAll<HTMLImageElement>('[data-testid="tweetPhoto"] img'))
    .filter((img) => !isQuoted(img))
    .map((img) => img.src)
    .filter((src) => src.startsWith("http"));
  const claimedDate = time?.getAttribute("datetime") ?? undefined;
  const author = cleanText(tweet.querySelector('[data-testid="User-Name"]')?.textContent) || undefined;

  return {
    // The title only names the account. Without it, the words in the picture are checked.
    text: tweetText || (imgs.length > 0 ? "" : cleanText(doc.title)),
    imageUrls: imgs.slice(0, 3),
    meta: {
      source_url: url,
      platform: "x",
      claimed_date: claimedDate,
      author,
    },
  };
}

// Links inside Facebook are names, times and hashtags; one that leads out (Facebook marks these in
// two ways) is a shared headline.
const LABELS = 'h2, h3, h4, a:not([href*="/l.php?"], [href*="fbclid="]), [role="button"]';

export function extractFacebookPost(doc: Document, url: string): ExtractedPost {
  const article = doc.querySelector('[role="article"]') ?? doc;
  // Without the message box, the longest text of the post itself: not the author's name (a heading),
  // a label or a button, and comments are articles of their own.
  const texts = Array.from(article.querySelectorAll('[dir="auto"]'))
    .filter((el) => (el.closest('[role="article"]') ?? doc) === article)
    .filter((el) => !el.closest(LABELS) && !el.querySelector("h2, h3, h4"))
    .map(visibleText)
    .sort((a, b) => b.length - a.length);
  const text = visibleText(article.querySelector('[data-ad-preview="message"]')) || (texts[0] ?? "");
  const imgs = Array.from(article.querySelectorAll<HTMLImageElement>("img"))
    .map((img) => img.src)
    .filter((src) => src.startsWith("http") && !src.includes("emoji"));
  const claimedDate =
    article.querySelector("time[datetime]")?.getAttribute("datetime") ?? undefined;

  return {
    text: text || (imgs.length > 0 ? "" : cleanText(doc.title)),
    imageUrls: imgs.slice(0, 3),
    meta: {
      source_url: url,
      platform: "facebook",
      claimed_date: claimedDate,
    },
  };
}

function resolveHttpUrl(raw: string | undefined, baseUrl: string): string | null {
  if (!raw) return null;
  try {
    const resolved = new URL(raw, baseUrl);
    if (resolved.protocol !== "http:" && resolved.protocol !== "https:") return null;
    if (/\.svg(\?|$)/i.test(resolved.pathname) || /logo|icon|avatar|emoji/i.test(resolved.pathname)) {
      return null;
    }
    return resolved.href;
  } catch {
    return null;
  }
}

export function extractGenericArticle(doc: Document, url: string): ExtractedPost {
  const ogTitle =
    getMetaContent(doc, 'meta[property="og:title"]') ??
    getMetaContent(doc, 'meta[name="twitter:title"]');
  const ogDesc =
    getMetaContent(doc, 'meta[property="og:description"]') ??
    getMetaContent(doc, 'meta[name="twitter:description"]') ??
    getMetaContent(doc, 'meta[name="description"]');
  const h1Text = cleanText(doc.querySelector("h1")?.textContent);
  const articleParas = Array.from(
    doc.querySelectorAll(
      "article p, main p, [itemprop='articleBody'] p, .story-content p, .article-content p, .post-content p"
    )
  )
    .map((el) => cleanText(el.textContent))
    .filter((p) => p.length >= 40)
    .slice(0, 2)
    .join(" ");

  const headline = ogTitle || h1Text || cleanText(doc.title);
  const body = ogDesc || articleParas;
  const withArticle =
    articleParas && body && body !== articleParas && !articleParas.includes(body)
      ? `${body} ${articleParas}`
      : body;
  const combined = cleanText(
    withArticle && !headline.includes(withArticle) ? `${headline}. ${withArticle}` : headline
  );

  const metaImages = [
    getMetaContent(doc, 'meta[property="og:image"]'),
    getMetaContent(doc, 'meta[property="og:image:secure_url"]'),
    getMetaContent(doc, 'meta[name="twitter:image"]'),
    getMetaContent(doc, 'meta[itemprop="image"]'),
  ]
    .map((candidate) => resolveHttpUrl(candidate, url))
    .filter((u): u is string => Boolean(u));

  const articleImgs = Array.from(
    doc.querySelectorAll<HTMLImageElement>("article img, main img, figure img")
  )
    .map((img) => resolveHttpUrl(img.getAttribute("src") ?? img.src, url))
    .filter((u): u is string => Boolean(u));
  const imageUrls = Array.from(new Set([...metaImages, ...articleImgs])).slice(0, 3);

  const claimedDate =
    getMetaContent(doc, 'meta[property="article:published_time"]') ??
    getMetaContent(doc, 'meta[property="og:published_time"]') ??
    getMetaContent(doc, 'meta[name="pubdate"]') ??
    doc.querySelector("time[datetime]")?.getAttribute("datetime") ??
    undefined;
  const author = getMetaContent(doc, 'meta[name="author"]');

  return {
    text: combined,
    imageUrls,
    meta: {
      source_url: url,
      platform: "web",
      claimed_date: claimedDate,
      author,
    },
  };
}

export function extractFromDocument(doc: Document, url: string): ExtractedPost {
  let hostname = "";
  try {
    hostname = new URL(url).hostname.toLowerCase();
  } catch {
    hostname = "";
  }

  if (hostname === "x.com" || hostname.endsWith(".x.com") || hostname.includes("twitter.com")) {
    return extractXPost(doc, url);
  }
  if (hostname.includes("facebook.com")) {
    return extractFacebookPost(doc, url);
  }
  return extractGenericArticle(doc, url);
}
