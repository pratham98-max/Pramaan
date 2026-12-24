---
title: "ADR-0008: The heatmap is shown, but labelled as not locating the edit"
type: decision
created: 2026-12-16
updated: 2026-12-20
sources:
  - code: apps/api/explain/gradcam.py
  - code: ml/image/gradcam_pointing.py
  - code: docs/results/gradcam_casia.md
verified_at: 1dfaeb8
---

# ADR-0008: The heatmap is shown, but labelled as not locating the edit

**Status:** replaced on 2026-12-20 by [[adr-0016-trufor-finds-edits]]: the app no longer shows this map.

## Context

The PRD asks for a Grad-CAM heatmap. A pointing test on 365 CASIA v2 test images with tamper masks
found the Grad-CAM peak inside the edit 8.0% of the time, exactly the chance rate (mean edited
share of the image); the ELA map scored 11.0% (`docs/results/gradcam_casia.md`, EA-25). The ViT
relies on image-wide compression cues, not the edited region.

## Decision

Keep the heatmap (it shows what the model weighted), and say so in its alt text: "The model
weighted the … region of the image most. This does not show where an edit is." Without a ViT the map is an ELA map and says "Compression
differences peak in …" instead. ViT predict and explain share a lock. See [[image-branch]].

## Alternatives rejected

- **Remove the heatmap.** It is a stated requirement and still honest about the model.
- **Present it as the edit's location.** The test shows that would be false.

## Consequences

- The demo script must not say the heatmap shows the edit ([[demo]]).
