---
title: "ADR-0018: The popup sends nothing until the user presses Verify"
type: decision
created: 2026-12-25
updated: 2026-12-25
sources:
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/lib/saved.ts
verified_at: 96525ec
---

# ADR-0018: The popup sends nothing until the user presses Verify

**Status:** accepted (user approval, 2026-12-25).

## Context

On opening, the popup read the page and, with 20 characters or more, sent its text to the API at once. The API may
pass it to Google, Groq and NewsAPI. On a page with a private message that happened before the user could read the
warning under the button, and it spent AI quota on pages nobody wanted checked.

## Decision

- Opening the popup reads the page and shows its text, photo and date. Only the Verify button sends them.
- Chrome closes the popup when the user opens a source, so a finished check is kept in `chrome.storage.session`: in
  memory only, one per tab, shown again only on the same page address, gone when the browser closes.
- A check that takes more than 60 seconds is stopped with its own message.

## Consequences

- One more click for each check.
- A result kept for a tab may be up to one browser session old. Changing the text, date or image removes it.

Related: [[extension]], [[state-machines]].
