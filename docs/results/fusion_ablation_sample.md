# Multimodal Fusion Ablation Results

| Variant | Arch | Support | Macro-F1 | Fake Recall | ECE (Cal) | Δ F1 vs Best Single | Note |
|---|---|---:|---:|---:|---:|---:|---|
| text_only | sklearn_mlp | 12 | 1.0000 | 1.0000 | 0.27432 | +0.0000 | OK |
| image_only | sklearn_mlp | 12 | 1.0000 | 1.0000 | 0.27432 | +0.0000 | OK |
| text_image | sklearn_mlp | 12 | 1.0000 | 1.0000 | 0.32055 | +0.0000 | OK |
| text_image_meta | sklearn_mlp | 12 | 1.0000 | 1.0000 | 0.16455 | +0.0000 | OK |
| full_with_evidence | sklearn_mlp | 12 | 1.0000 | 1.0000 | 0.20376 | +0.0000 | OK |
