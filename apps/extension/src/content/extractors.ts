import type { VerifyMeta } from "../types/api";

export interface ExtractedPost {
  text: string;
  imageUrls: string[];
  meta: VerifyMeta;
}

function cleanText(raw: string | null | undefined): string {
  return (raw ?? "").replace(/\s+/g, " ").trim().slice(0, 5000);
}

function getMetaContent(doc: Document, selector: string): string | undefined {
  const el = doc.querySelector(selector);
  const content = el?.getAttribute("content")?.trim();
  return content || undefined;
}

export function extractXPost(doc: Document, url: string): ExtractedPost {
  const tweetText = cleanText(doc.querySelector('[data-testid="tweetText"]')?.textContent);
  const imgs = Array.from(doc.querySelectorAll<HTMLImageElement>('[data-testid="tweetPhoto"] img'))
    .map((img) => img.src)
    .filter((src) => src.startsWith("http"));
  const claimedDate = doc.querySelector("article time[datetime]")?.getAttribute("datetime") ?? undefined;
  const author = cleanText(doc.querySelector('[data-testid="User-Name"]')?.textContent) || undefined;

  return {
    text: tweetText || cleanText(doc.title),
    imageUrls: imgs.slice(0, 3),
    meta: {
      source_url: url,
      platform: "x",
      claimed_date: claimedDate,
      author,
    },
  };
}

export function extractFacebookPost(doc: Document, url: string): ExtractedPost {
  const article = doc.querySelector('[role="article"]') ?? doc;
  const msgEl =
    article.querySelector('[data-ad-preview="message"]') ??
    article.querySelector('[dir="auto"]');
  const text = cleanText(msgEl?.textContent);
  const imgs = Array.from(article.querySelectorAll<HTMLImageElement>("img"))
    .map((img) => img.src)
    .filter((src) => src.startsWith("http") && !src.includes("emoji"));
  const claimedDate =
    article.querySelector("time[datetime]")?.getAttribute("datetime") ?? undefined;

  return {
    text: text || cleanText(doc.title),
    imageUrls: imgs.slice(0, 3),
    meta: {
      source_url: url,
      platform: "facebook",
      claimed_date: claimedDate,
    },
  };
}

export function extractGenericArticle(doc: Document, url: string): ExtractedPost {
  const ogTitle = getMetaContent(doc, 'meta[property="og:title"]');
  const ogDesc =
    getMetaContent(doc, 'meta[property="og:description"]') ??
    getMetaContent(doc, 'meta[name="description"]');
  const h1Text = cleanText(doc.querySelector("h1")?.textContent);
  const firstPara = cleanText(doc.querySelector("article p, main p")?.textContent);

  const headline = ogTitle || h1Text || cleanText(doc.title);
  const body = ogDesc || firstPara;
  const combined = cleanText(body && !headline.includes(body) ? `${headline}. ${body}` : headline);

  const ogImage = getMetaContent(doc, 'meta[property="og:image"]');
  const articleImgs = Array.from(doc.querySelectorAll<HTMLImageElement>("article img"))
    .map((img) => img.src)
    .filter((src) => src.startsWith("http"));
  const imageUrls = Array.from(new Set([...(ogImage ? [ogImage] : []), ...articleImgs])).slice(0, 3);

  const claimedDate =
    getMetaContent(doc, 'meta[property="article:published_time"]') ??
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
