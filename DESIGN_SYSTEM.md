# DESIGN_SYSTEM.md — Pramaan

Scope: Chrome extension popup / side panel (360–420 px wide) and the small admin/feedback review web page. All values below are tokens; code must reference tokens, never raw values.

## 1. Brand direction

**Personality:** calm, trustworthy, newsroom-meets-lab. Not alarmist: avoid red-siren aesthetics, so people don't panic or tune out. Feels like a careful fact-checker's notebook: warm paper background, ink-dark text, one confident accent, evidence presented like citations.

**Principles**
1. **Evidence before verdict-drama.** The verdict and its reasons are always shown together; a number only when a fact-check or an earlier copy of the picture decided it.
2. **Plain language first, technical detail on demand.**
3. **Regional scripts are first-class.** Devanagari, Tamil and Bengali get equal typographic care.
4. **Never rely on colour alone.**

## 2. Color tokens

Define in `src/styles/tokens.css` (`:root`, plus `[data-theme="dark"]`).

| Token | Light | Dark | Use |
|---|---|---|---|
| `--color-bg` | `#FAF7F2` | `#14161A` | Page background (warm paper) |
| `--color-surface` | `#FFFFFF` | `#1D2026` | Cards |
| `--color-surface-2` | `#F2EEE7` | `#262A32` | Nested blocks, code, highlights bg |
| `--color-border` | `#E3DDD2` | `#343944` | Hairlines |
| `--color-text` | `#1B1F24` | `#ECEFF3` | Primary text |
| `--color-text-muted` | `#5B6470` | `#A3ACB8` | Secondary text |
| `--color-primary` | `#1F4E8C` | `#7FB0F0` | Actions, links, focus |
| `--color-primary-contrast` | `#FFFFFF` | `#0B1220` | Text on primary |
| `--color-accent` | `#C8791A` | `#E8A24A` | Highlights, "evidence" marker |
| `--verdict-credible` | `#1E7B4F` | `#5CC48F` | Score 80–100 |
| `--verdict-likely-credible` | `#5A8F2E` | `#9CCB68` | 60–79 |
| `--verdict-uncertain` | `#8A6D00` | `#E0C04A` | 40–59 or insufficient evidence |
| `--verdict-likely-false` | `#C2570C` | `#F0924F` | 20–39 |
| `--verdict-false` | `#B3261E` | `#F28B82` | 0–19 |
| `--color-highlight-risk` | `#F9D9D4` | `#4A2623` | Words that pushed toward "misleading" |
| `--color-highlight-safe` | `#D8EEDF` | `#1F3A2B` | Words that pushed toward "credible" |
| `--color-focus` | `#1F4E8C` | `#7FB0F0` | 2 px focus ring |

Each verdict has a paired tint token (`--verdict-*-bg`, ~12 % alpha) for badges.

**Score semantics:** score = confidence the post is *credible* (100 = well supported). Bands and thresholds live in `config/thresholds.yaml`, mirrored in `src/lib/bands.ts`; do not hard-code.

## 3. Typography

| Role | Font stack |
|---|---|
| UI (Latin) | `"Inter", system-ui, sans-serif` |
| Devanagari (mr, hi) | `"Noto Sans Devanagari", "Inter", sans-serif` |
| Tamil | `"Noto Sans Tamil", "Inter", sans-serif` |
| Bengali | `"Noto Sans Bengali", "Inter", sans-serif` |
| Headings/score | `"Source Serif 4", Georgia, serif` (editorial feel) |
| Mono (ids, model versions) | `"JetBrains Mono", ui-monospace, monospace` |

Bundle fonts locally in the extension (MV3 forbids remote code; avoid remote font calls for privacy). Apply `:lang(mr|hi|ta|bn)` rules to switch stacks.

| Token | Size / line-height | Weight | Use |
|---|---|---|---|
| `--text-display` | 40 / 44 | 600 serif | Score number |
| `--text-h1` | 20 / 28 | 600 serif | Panel title |
| `--text-h2` | 16 / 24 | 600 | Section titles |
| `--text-body` | 14 / 22 | 400 | Default |
| `--text-small` | 12 / 18 | 400 | Meta, captions |
| `--text-mono` | 12 / 18 | 400 | Technical |

Indic scripts: use line-height ×1.15 over the Latin value (taller glyphs, matras). Minimum 14 px for body in any script.

## 4. Spacing

4-px base scale: `--space-1: 4px` · `2: 8px` · `3: 12px` · `4: 16px` · `5: 24px` · `6: 32px` · `7: 48px`.
Card padding `--space-4`; gap between cards `--space-3`; popup side padding `--space-4`.

## 5. Radius & shadows

| Token | Value | Use |
|---|---|---|
| `--radius-sm` | 6px | Badges, inputs |
| `--radius-md` | 10px | Buttons, cards |
| `--radius-lg` | 16px | Modals/sheet |
| `--radius-full` | 999px | Pills, gauge ends |
| `--shadow-1` | `0 1px 2px rgb(20 24 30 / .08)` | Cards |
| `--shadow-2` | `0 6px 20px rgb(20 24 30 / .14)` | Modals, popovers |

Prefer 1 px borders over shadows; shadows only for elevation (modals, dropdowns). Dark mode: borders carry elevation, shadows off.

## 6. Components

| Component | Spec |
|---|---|
| **Button** | Variants `primary` (filled), `secondary` (outline), `ghost` (text). Height 40 (sm 32). Radius md. Icon + label. One primary per view. |
| **Input / Textarea** | Border 1 px `--color-border`, radius sm, padding 12. Label above; helper/error text below. Character counter for text (max 5,000). |
| **Dropzone** | Dashed border, icon, "Drop image or click". Shows thumbnail + remove after upload. |
| **Card** | Surface bg, border, radius md, padding 16, shadow-1. |
| **ScoreGauge** | Semi-circular gauge 0–100; big serif number; band label + icon beneath. Animates ≤ 600 ms (respect reduced motion). |
| **VerdictBadge** | Pill with icon + text: ✓ Credible, ✓ Likely credible, ? Uncertain, ! Likely misleading, ✕ Misleading. Uses `--verdict-*` + `-bg`. |
| **ReasonList** | Max 5 items, each: icon (match/mismatch/clock/source/image), one sentence ≤ 120 chars, optional "details" chevron. |
| **EvidenceItem** | Publisher favicon + name, headline (2 lines clamp), date, stance chip (Supports / Contradicts / Related), external-link icon. Opens in new tab with `rel="noopener noreferrer"`. |
| **BranchBreakdown** | Four horizontal bars: Text, Image, Consistency, Metadata, with value + 1-line meaning. |
| **TextHighlight** | Inline `<mark>` spans using `--color-highlight-risk/safe`; legend beneath; intensity by attribution magnitude (3 levels). |
| **HeatmapOverlay** | Grad-CAM over image; opacity slider (default 50 %); toggle "Show original". Alt text describes the highlighted region. |
| **ImageCompare** | Side-by-side: user's image vs. earlier appearance found (with source, date). |
| **Tabs** | `Result · Why · Sources`; arrow-key navigation. |
| **FeedbackSheet** | Bottom sheet: radio (Actually credible / Actually misleading / Not sure) + optional note + submit. |
| **LanguageSwitcher** | Select with native names: English, मराठी, हिन्दी, தமிழ், বাংলা. |
| **Toast** | Bottom, 4 s, polite live region. |
| **Skeleton** | Shimmer blocks matching final layout. |

## 7. States

| State | Behaviour |
|---|---|
| **Hover** | Buttons darken 6 %; cards border → `--color-primary` at 40 %; cursor pointer only on interactive elements. |
| **Focus** | 2 px `--color-focus` ring + 2 px offset, always visible on keyboard focus (`:focus-visible`). |
| **Active** | Scale 0.98 for buttons, 80 ms. |
| **Disabled** | 45 % opacity, `aria-disabled`, no hover effects, explain why in tooltip if non-obvious. |
| **Loading** | Per-branch progress list (Reading post → Text → Image → Evidence → Combining); skeleton for result card; cancel button. |
| **Empty** | Illustration-free: icon + "Open a post and press Verify, or paste text below." |
| **Error** | `ErrorState`: what happened, what to do, retry button; no stack traces. Distinguish: server down, image too large, unsupported language, timeout. |
| **Partial** | If a branch fails, show others with "Image check unavailable" and lower confidence note. |
| **Not enough evidence** | Uncertain badge, no number, and one neutral sentence that fits the cause, such as "We found no fact-check of this claim, so we cannot say whether it is true or false."  |

## 8. Responsive rules

| Surface | Width | Layout |
|---|---|---|
| Popup | 360–400 px | Single column; fixed header (logo, language); scrollable body; sticky footer with primary action |
| Side panel | 320–480 px | Same as popup, taller; tabs persist |
| Admin / review page | ≥ 1024 px desktop; ≥ 768 tablet; ≥ 360 mobile | Breakpoints `sm 480`, `md 768`, `lg 1024`; table → card list under 768 |

Touch targets ≥ 44 × 44 px on touch surfaces; ≥ 32 px in popup with 8 px spacing. Support text scaling to 200 % without clipping.

## 9. Accessibility

- WCAG 2.2 AA: text contrast ≥ 4.5:1, UI components/graphics ≥ 3:1 (verify both themes; run `axe` in CI).
- Semantic HTML: `<header>`, `<main>`, `<nav>`, `<button>` (not clickable divs), `<ul>` for lists, headings in order.
- ScoreGauge: `role="meter"` with `aria-valuenow/min/max` and `aria-valuetext="72 out of 100, likely credible"`.
- Live regions: loading/result announcements via `aria-live="polite"`.
- Full keyboard operation; logical tab order; `Esc` closes sheets; focus returns to trigger.
- `prefers-reduced-motion`: disable gauge/skeleton animation. `prefers-color-scheme` sets default theme.
- Set `lang` on text blocks that differ from UI language (screen readers pronounce Marathi correctly).
- Icons have text equivalents; heatmaps have text description of key regions.
- Don't use colour alone: every band has icon + label; stance chips have text.
