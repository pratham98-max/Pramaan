# Pramaan Evaluation Summary (CPU / Smoke Fixtures)

> Note: Metrics below were computed on local smoke fixtures and CPU baselines. 
> Full GPU Colab runs and the n >= 15 user study remain `TBD` until executed.

| Area | Scope | Key Result |
|---|---|---|
| Text baseline (`tfidf-lr`) | `text_50_sample.jsonl` (10 test rows) | Macro-F1 `0.8990`, Fake Recall `1.0000`, Cal ECE `0.14145` |
| Image ELA baseline | Synthetic CASIA-style sample (8 test imgs) | Acc `1.0000`, Macro-F1 `1.0000` |
| Fusion (`sklearn_mlp` full) | Synthetic 12-row multimodal sample | Macro-F1 `1.0000`, ΔF1 `+0.0000` |
| Retrieval (`numpy`) | 2-query smoke corpus | Recall@1 `1.0000`, Recall@5 `1.0000` |
| Explainability (SHAP vs LIME) | 10 sample texts | SHAP drop `0.077` (22.665 ms) vs LIME `0.076` (114.519 ms) |
| API Latency (ASGI CPU) | 5 runs/mode | Text p50 `13.79 ms` (p95 `42.97 ms`); Text+Img p50 `18.17 ms` (p95 `21.03 ms`) |
| Full Colab XLM-R / ViT / MM-LLM / User Study | Held-out benchmarks | `TBD` |
