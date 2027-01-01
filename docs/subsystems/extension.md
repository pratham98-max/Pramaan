---
title: Chrome extension (popup)
type: subsystem
created: 2026-12-16
updated: 2027-01-01
sources:
  - code: apps/extension/manifest.json
  - code: apps/extension/package.json
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/lib/api.ts
  - code: apps/extension/src/lib/examples.ts
  - code: apps/extension/src/lib/mock.ts
  - code: apps/extension/src/lib/bands.ts
  - code: apps/extension/src/lib/saved.ts
  - code: apps/extension/src/lib/pib.ts
  - code: apps/extension/src/components/AskPib.tsx
  - code: apps/extension/src/components/FactCheckers.tsx
  - code: apps/extension/src/components/WikipediaCard.tsx
  - code: apps/extension/src/lib/verdict.ts
  - code: apps/extension/src/content/extractors.ts
  - code: apps/extension/src/background/index.ts
  - code: apps/extension/src/i18n/index.ts
  - code: apps/extension/src/types/api.ts
verified_at: 9a162ba
---

# Chrome extension (popup)

Manifest V3, React 18, TypeScript, Vite, Tailwind with the tokens of `DESIGN_SYSTEM.md`.
Permissions: `activeTab`, `scripting`, `storage` (`apps/extension/manifest.json`).

- **Popup** (`apps/extension/src/popup/Popup.tsx`): paste text, drop an image, set the claimed
  date and interface language, then shows the verdict, reasons, evidence, the
  branch breakdown, highlighted words, the heatmap and the earlier-image comparison.
- **Content script** (`apps/extension/src/content/extractors.ts`): reads the post text, first
  image, time and author from X and Facebook pages so the popup can pre-fill them.
- **On open** the popup reads the page and fills in the form. It sends nothing until the user presses Verify
  ([[adr-0018-nothing-sent-until-verify]]); a note under the button names the services (`input.privacyNotice`).
- **A picture alone** can be checked: leave the text empty. The result shows "Words read from the picture"
  ([[adr-0019-words-in-a-picture]]), and "Correct these words" puts them in the text field. A post on X or Facebook that is only a picture is read the same way.
- **The verdict** (`apps/extension/src/lib/verdict.ts`): a score only when something decided the result. Otherwise only
  "Uncertain" and a sentence for the cause: nothing was found, only related sources were found, fact-checkers disagree, the
  check could not be finished, or no words were found in the picture. Confirmed news with a doubtful picture keeps its
  number (50), because a rating was found.
- **Checked by** and **Copy a reply** (`apps/extension/src/components/FactCheckers.tsx`): the fact-checkers whose rating decided
  the result, right under it, and an answer for a group chat with the post's first words and up to two links. Nothing is
  sent: the user pastes it. Links inside the post are left out of it, because they may lead to the scam (`LINK`,
  `apps/extension/src/lib/verdict.ts`).
- **What Wikipedia says** (`apps/extension/src/components/WikipediaCard.tsx`): one sentence beside an unrated post
  ([[adr-0021-wikipedia-and-picture-search]]).
- **Ask PIB Fact Check** (`apps/extension/src/lib/pib.ts`): only on an uncertain result, never for sample data. It opens
  the Government's public WhatsApp hotline with the post's text filled in; the user still presses Send, and adds the
  picture by hand, because a WhatsApp link cannot carry one.
- **What is kept** (`apps/extension/src/lib/saved.ts`): the interface language, and the last finished check of each tab.
- **Examples** (`apps/extension/src/lib/examples.ts`): three links fill in a real post and, like a page that is read, wait
  for Verify.
- **Time limits**: 60 s for a check, 8 s for loading the page's photo.
- **Background worker**: registers nothing yet; the popup is the only entry point.
- **API client** (`apps/extension/src/lib/api.ts`): `VITE_API_BASE_URL`, default
  `http://localhost:8000`; errors are mapped to `server_down`, `image_too_large`,
  `unsupported_media`, `timeout`, `rate_limited` (429, its own "too many checks" message) and `unknown`.
- **Languages**: `src/i18n/{en,hi,mr,ta,bn}.json`. The hi, mr, ta and bn strings still need a
  native-speaker check.

> ⚠️ A text that names a button or a tab takes the name from that button's own text: `$t(input.verifyBtn)`. The Hindi and
> Marathi help once named a button that did not exist.

> ⚠️ Send the picture's address together with the picture. The server checks the file and only searches by the address.

> ⚠️ The popup must never show a made-up result: `apps/extension/src/lib/mock.ts` is for the tests only. Every example must
> also be in `POSTS` of `scripts/start_demo.py`, so that it is checked before a demonstration; a test compares the two.
> An answer with `is_stub: true` would be marked as sample data, but the server never sends one.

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

> ⚠️ The hotline number is copied from PIB's own FAQ page (address in `apps/extension/src/lib/pib.ts`). Check it there before a
> demonstration. PIB only answers questions about the Central Government; the hint under the button says so.

> ⚠️ The popup shows no match percentage: live results carry a fixed `similarity` (0.80 for Google)
> or a word-overlap formula, not a measurement.

> ⚠️ Only the newest request may change the popup. Verify, Cancel and the examples all call
> `startNewRequest`, and anything that waits (a check, a page read) compares `abortRef.current`
> afterwards and stops if it changed. A page read also compares `readRef`, so an older read still
> loading its image cannot overwrite a newer one. New asynchronous code in
> `apps/extension/src/popup/Popup.tsx` must do the same.

> ⚠️ The read page's link, author, date and image stay only while the text is the page's text or a part of
> it. Correcting a typo in it also drops them; press "Read page post" to get them back. A date or image the
> user added is kept. States: [[state-machines]].

> ⚠️ An empty text field still belongs to the page only while the page's own picture is there. Otherwise a picture of the
> user's own is sent with the article's date and called old (`isPageText` and `pictureCheckedRef` in
> `apps/extension/src/popup/Popup.tsx`). After a check of the page's picture alone, typed words keep the picture and its
> date but drop the page's link, which nobody can see.

> ⚠️ A Facebook post without a message box is read by its longest text that is not a heading, button or link within
> Facebook; the headline of a shared news link (`/l.php?` or `fbclid=` in its address) is read. When Facebook
> changes its markup, a post that is only a picture may again be read as its author's name; look at the text before
> pressing Verify.

Commands: `npm run lint`, `npm run typecheck`, `npm test` (vitest), `npm run build` (to
`apps/extension/dist`, loaded unpacked in Chrome; see [[demo]]). `make package-extension` zips it.
