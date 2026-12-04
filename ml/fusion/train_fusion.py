"""Fusion model training (PyTorch EarlyMLP / CrossAttention + CPU MLP baseline) and calibration."""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.common.calibration import TemperatureScaler, compute_ece
from ml.common.metrics import compute_per_language_metrics
from ml.common.seed import set_seed
from ml.fusion.build_features import AblationMode, FeatureBundle, slice_ablation_features

FusionArch = Literal["early_mlp", "cross_attention"]


@dataclass(frozen=True)
class FusionRunResult:
    """Calibrated metrics and hyperparameters for one fusion training run."""

    arch: str
    mode: str
    seed: int
    temperature: float
    ece_uncalibrated: float
    ece_calibrated: float
    metrics_by_lang: dict[str, dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-serializable dictionary."""
        return asdict(self)


def load_thresholds(config_path: Path = Path("config/thresholds.yaml")) -> dict[str, Any]:
    """Load score band thresholds and evidence gate settings from YAML."""
    if not config_path.exists():
        return {}
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, dict) else {}


def calibrate_prob_to_score(
    p_credible: float,
    insufficient_evidence: bool = False,
    thresholds: dict[str, Any] | None = None,
) -> tuple[int, str]:
    """Convert calibrated P(credible) in [0, 1] to (score 0-100, verdict band)."""
    cfg = thresholds if thresholds is not None else load_thresholds()
    clamped = max(0.0, min(1.0, p_credible))
    score = int(round(100.0 * clamped))

    gate_cfg = cfg.get("evidence_gate", {})
    uncertain_cap = int(gate_cfg.get("uncertain_score_cap", 59))
    if insufficient_evidence:
        return min(score, uncertain_cap), "uncertain"

    bands_cfg = cfg.get("bands", {})
    ordered_bands = ("credible", "likely_credible", "uncertain", "likely_false", "false")
    defaults = {
        "credible": (80, 100),
        "likely_credible": (60, 79),
        "uncertain": (40, 59),
        "likely_false": (20, 39),
        "false": (0, 19),
    }
    for band in ordered_bands:
        b = bands_cfg.get(band, {})
        low = int(b.get("min", defaults[band][0]))
        high = int(b.get("max", defaults[band][1]))
        if low <= score <= high:
            return score, band
    return score, "uncertain"


def _get_git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except Exception:
        return "unknown"


def _probs_to_logits(probs: NDArray[np.float64]) -> NDArray[np.float64]:
    clipped = np.clip(probs, 1e-6, 1.0 - 1e-6)
    return np.asarray(np.log(clipped), dtype=np.float64)


def _evaluate_logits(
    logits: NDArray[np.float64],
    val_bundle: FeatureBundle,
    arch: str,
    mode: str,
    seed: int,
) -> FusionRunResult:
    y_true = [int(v) for v in np.asarray(val_bundle.labels).ravel().tolist()]
    raw_probs = TemperatureScaler(1.0).predict_proba(logits)[:, 1]
    ece_raw = compute_ece(raw_probs, y_true)

    scaler = TemperatureScaler()
    scaler.fit(logits, y_true)
    cal_probs = scaler.predict_proba(logits)[:, 1]
    ece_cal = compute_ece(cal_probs, y_true)
    y_pred = [int(p >= 0.5) for p in cal_probs]

    return FusionRunResult(
        arch=arch,
        mode=mode,
        seed=seed,
        temperature=round(scaler.temperature, 4),
        ece_uncalibrated=ece_raw,
        ece_calibrated=ece_cal,
        metrics_by_lang=compute_per_language_metrics(y_true, y_pred, val_bundle.langs),
    )


def train_sklearn_fusion(
    train_bundle: FeatureBundle,
    val_bundle: FeatureBundle,
    mode: AblationMode = "full_with_evidence",
    seed: int = 42,
) -> FusionRunResult:
    """Train a CPU-fast StandardScaler + MLPClassifier fusion baseline."""
    set_seed(seed)
    x_train = slice_ablation_features(train_bundle, mode)
    x_val = slice_ablation_features(val_bundle, mode)
    y_train = train_bundle.labels

    clf = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "mlp",
                MLPClassifier(
                    hidden_layer_sizes=(64, 32),
                    max_iter=300,
                    random_state=seed,
                    early_stopping=len(y_train) >= 20,
                    n_iter_no_change=10,
                ),
            ),
        ]
    )
    clf.fit(x_train, y_train)
    probs = np.asarray(clf.predict_proba(x_val), dtype=np.float64)
    if probs.shape[1] == 1:
        p1 = probs[:, 0] if clf.classes_[0] == 1 else 1.0 - probs[:, 0]
        probs = np.stack([1.0 - p1, p1], axis=1)
    logits = _probs_to_logits(probs)
    return _evaluate_logits(logits, val_bundle, arch="sklearn_mlp", mode=mode, seed=seed)


def train_pytorch_fusion(
    train_bundle: FeatureBundle,
    val_bundle: FeatureBundle,
    arch: FusionArch = "cross_attention",
    mode: AblationMode = "full_with_evidence",
    epochs: int = 15,
    batch_size: int = 32,
    lr: float = 3e-4,
    seed: int = 42,
    use_wandb: bool = False,
    output_dir: Path | None = None,
) -> FusionRunResult:
    """Train EarlyFusionMLP or CrossAttentionFusion in PyTorch (Colab T4 friendly)."""
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset

    from ml.fusion.models import CrossAttentionFusion, EarlyFusionMLP

    set_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    if arch == "cross_attention" and mode == "full_with_evidence":
        t_tr = torch.tensor(train_bundle.text_emb, dtype=torch.float32)
        i_tr = torch.tensor(train_bundle.image_emb, dtype=torch.float32)
        a_tr = torch.tensor(
            np.concatenate(
                [train_bundle.clip_sim, train_bundle.meta_feats, train_bundle.evidence_feats],
                axis=1,
            ),
            dtype=torch.float32,
        )
        t_va = torch.tensor(val_bundle.text_emb, dtype=torch.float32)
        i_va = torch.tensor(val_bundle.image_emb, dtype=torch.float32)
        a_va = torch.tensor(
            np.concatenate(
                [val_bundle.clip_sim, val_bundle.meta_feats, val_bundle.evidence_feats],
                axis=1,
            ),
            dtype=torch.float32,
        )
        y_tr = torch.tensor(train_bundle.labels, dtype=torch.long)
        model: nn.Module = CrossAttentionFusion(
            text_dim=t_tr.shape[1],
            image_dim=i_tr.shape[1],
            aux_dim=a_tr.shape[1],
        ).to(device)
        loader = DataLoader(
            TensorDataset(t_tr, i_tr, a_tr, y_tr), batch_size=batch_size, shuffle=True
        )
    else:
        x_tr = torch.tensor(slice_ablation_features(train_bundle, mode), dtype=torch.float32)
        x_va = torch.tensor(slice_ablation_features(val_bundle, mode), dtype=torch.float32)
        y_tr = torch.tensor(train_bundle.labels, dtype=torch.long)
        model = EarlyFusionMLP(input_dim=x_tr.shape[1]).to(device)
        loader = DataLoader(TensorDataset(x_tr, y_tr), batch_size=batch_size, shuffle=True)

    if use_wandb:
        import wandb

        wandb.init(
            project="pramaan-fusion",
            config={"arch": arch, "mode": mode, "seed": seed, "lr": lr, "git_sha": _get_git_sha()},
        )

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    criterion = nn.CrossEntropyLoss()

    model.train()
    for _ in range(epochs):
        for batch in loader:
            optimizer.zero_grad()
            if len(batch) == 4:
                bt, bi, ba, by = (b.to(device) for b in batch)
                logits_t = model(bt, bi, ba)
            else:
                bx, by = (b.to(device) for b in batch)
                logits_t = model(bx)
            loss = criterion(logits_t, by)
            loss.backward()
            optimizer.step()

    model.eval()
    with torch.no_grad():
        if arch == "cross_attention" and mode == "full_with_evidence":
            val_logits = model(t_va.to(device), i_va.to(device), a_va.to(device)).cpu().numpy()
        else:
            val_logits = model(x_va.to(device)).cpu().numpy()

    result = _evaluate_logits(
        np.asarray(val_logits, dtype=np.float64), val_bundle, arch, mode, seed
    )

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), output_dir / f"{arch}_{mode}.pt")
        (output_dir / f"{arch}_{mode}_metrics.json").write_text(
            json.dumps(result.to_dict(), indent=2),
            encoding="utf-8",
        )

    if use_wandb:
        import wandb

        wandb.log(
            {
                "overall_macro_f1": result.metrics_by_lang["overall"]["macro_f1"],
                "overall_fake_recall": result.metrics_by_lang["overall"]["fake_recall"],
                "ece_calibrated": result.ece_calibrated,
            }
        )
        wandb.finish()

    return result


def main() -> None:
    """CLI entrypoint for training fusion models on cached FeatureBundle files."""
    parser = argparse.ArgumentParser(description="Train Pramaan multimodal fusion model")
    parser.add_argument("--train-cache", type=Path, required=True)
    parser.add_argument("--val-cache", type=Path, required=True)
    parser.add_argument("--backend", choices=["pytorch", "sklearn"], default="pytorch")
    parser.add_argument(
        "--arch", choices=["early_mlp", "cross_attention"], default="cross_attention"
    )
    parser.add_argument("--mode", default="full_with_evidence")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--wandb", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=Path("models/fusion"))
    args = parser.parse_args()

    train_b = FeatureBundle.load(args.train_cache)
    val_b = FeatureBundle.load(args.val_cache)
    mode: AblationMode = args.mode
    if args.backend == "sklearn":
        res = train_sklearn_fusion(train_b, val_b, mode=mode, seed=args.seed)
    else:
        res = train_pytorch_fusion(
            train_b,
            val_b,
            arch=args.arch,
            mode=mode,
            seed=args.seed,
            use_wandb=args.wandb,
            output_dir=args.out_dir,
        )
    print(json.dumps(res.to_dict(), indent=2))


if __name__ == "__main__":
    main()
