---
title: Chrome extension (popup)
type: subsystem
created: 2026-12-16
updated: 2026-12-25
sources:
  - code: apps/extension/manifest.json
  - code: apps/extension/package.json
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/lib/api.ts
  - code: apps/extension/src/lib/mock.ts
  - code: apps/extension/src/lib/bands.ts
  - code: apps/extension/src/lib/saved.ts
  - code: apps/extension/src/content/extractors.ts
  - code: apps/extension/src/background/index.ts
  - code: apps/extension/src/i18n/index.ts
  - code: apps/extension/src/types/api.ts
verified_at: 96525ec
---

# Chrome extension (popup)

Manifest V3, React 18, TypeScript, Vite, Tailwind with the tokens of `DESIGN_SYSTEM.md`.
Permissions: `activeTab`, `scripting`, `storage` (`apps/extension/manifest.json`).

- **Popup** (`apps/extension/src/popup/Popup.tsx`): paste text, drop an image, set the claimed
  date and interface language, then shows the score gauge, verdict badge, reasons, evidence, the
  branch breakdown, highlighted words, the heatmap and the earlier-image comparison.
- **Content script** (`apps/extension/src/content/extractors.ts`): reads the post text, first
  image, time and author from X and Facebook pages so the popup can pre-fill them.
- **On open** the popup reads the page and fills in the form. It sends nothing until the user presses Verify
  ([[adr-0018-nothing-sent-until-verify]]); a note under the button names the services (`input.privacyNotice`).
- **What is kept** (`apps/extension/src/lib/saved.ts`): the interface language, and the last finished check of each tab.
- **Time limits**: 60 s for a check, 8 s for loading the page's photo.
- **Background worker**: registers nothing yet; the popup is the only entry point.
- **API client** (`apps/extension/src/lib/api.ts`): `VITE_API_BASE_URL`, default
  `http://localhost:8000`; errors are mapped to `server_down`, `image_too_large`,
  `unsupported_media`, `timeout`, `rate_limited` (429, its own "too many checks" message) and `unknown`.
- **Languages**: `src/i18n/{en,hi,mr,ta,bn}.json`. The hi, mr, ta and bn strings still need a
  native-speaker check.

> ⚠️ The demo presets and the "Preview mock result" button on the error screen show canned
> responses from `apps/extension/src/lib/mock.ts` with `is_stub: true`; the popup then shows "Demo data: a sample
> result, not a real check." and does not send feedback. Never present them as a live verification.

> ⚠️ The popup imports the hand-written `apps/extension/src/types/api.ts`.
> `apps/extension/src/types/api.generated.ts` comes
> from `make types` (OpenAPI export, then `openapi-typescript`) and nothing imports it, so
> regenerating alone changes nothing the extension uses. After changing the Pydantic schema in
> `apps/api/schemas/verify.py`, regenerate and then update `apps/extension/src/types/api.ts` by hand to match. Ask before
> changing the API schema (`AGENTS.md`).

> ⚠️ X and Facebook change their markup often; the selectors in `apps/extension/src/content/extractors.ts` (for example
> `[data-testid="tweetText"]`) are the first thing to check when pre-fill stops working.

> ⚠️ An X reply page lists the parent tweets first. `findTweet` picks the one whose time links to the
> opened status; read text, photo, date and author from that one only. A quoted tweet is a `div[role="link"]` inside
> the tweet, with a photo, text and date of its own: `isQuoted` skips it.

> ⚠️ When the opened tweet is not in the page yet, or on a timeline, the first tweet is read without a warning. Look at
> the text in the popup before pressing Verify.

> ⚠️ Read Facebook text with `innerText`, not `textContent`: the latter joins the lines ("newsRBI bans"), so the wrong
> words are searched.

> ⚠️ The popup shows no match percentage: live results carry a fixed `similarity` (0.80 for Google)
> or a word-overlap formula, not a measurement.

> ⚠️ Only the newest request may change the popup. Verify, Cancel and the demo presets all call
> `startNewRequest`, and anything that waits (a check, a page read) compares `abortRef.current`
> afterwards and stops if it changed. A page read also compares `readRef`, so an older read still
> loading its image cannot overwrite a newer one. New asynchronous code in
> `apps/extension/src/popup/Popup.tsx` must do the same.

> ⚠️ The read page's link, author, date and image stay only while the text is the page's text or a part of
> it. Correcting a typo in it also drops them; press "Read page post" to get them back. A date or image the
> user added is kept. States: [[state-machines]].

Commands: `npm run lint`, `npm run typecheck`, `npm test` (vitest), `npm run build` (to
`apps/extension/dist`, loaded unpacked in Chrome; see [[demo]]). `make package-extension` zips it.
