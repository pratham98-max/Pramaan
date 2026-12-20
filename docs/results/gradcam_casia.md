# Does the heatmap point at the edit? (CASIA v2 test split)

365 tampered test images with a tamper mask. A hit: the map's brightest point is inside the edited area. Rebuild: `python -m ml.image.gradcam_pointing`.

| Map | Peak inside the edit |
|---|---|
| Grad-CAM from the ViT (shown by the app until TruFor) | 0.080 |
| Error-level map | 0.110 |
| Chance (average edited share of the image) | 0.080 |

- The map shows what the model weighted, not where an image was edited.
