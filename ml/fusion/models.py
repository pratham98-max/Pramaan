"""PyTorch early-fusion MLP and cross-attention fusion architectures."""

from __future__ import annotations

from typing import Any

import torch
from torch import Tensor, nn


class EarlyFusionMLP(nn.Module):  # type: ignore[misc]
    """Baseline early-fusion MLP over concatenated multimodal feature vectors."""

    def __init__(
        self,
        input_dim: int,
        hidden_dim: int = 256,
        dropout: float = 0.25,
        num_classes: int = 2,
    ) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(input_dim),
            nn.Linear(input_dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, num_classes),
        )

    def forward(self, features: Tensor) -> Tensor:
        """Return classification logits [B, num_classes] from concatenated features."""
        return self.net(features)


class CrossAttentionFusion(nn.Module):  # type: ignore[misc]
    """Cross-modal attention fusion over text, image, and auxiliary (meta+evidence) tokens."""

    def __init__(
        self,
        text_dim: int,
        image_dim: int,
        aux_dim: int,
        d_model: int = 128,
        num_heads: int = 4,
        dropout: float = 0.2,
        num_classes: int = 2,
    ) -> None:
        super().__init__()
        self.text_proj = nn.Sequential(nn.LayerNorm(text_dim), nn.Linear(text_dim, d_model))
        self.image_proj = nn.Sequential(nn.LayerNorm(image_dim), nn.Linear(image_dim, d_model))
        self.aux_proj = nn.Sequential(nn.LayerNorm(aux_dim), nn.Linear(aux_dim, d_model))

        self.cross_attn = nn.MultiheadAttention(
            embed_dim=d_model,
            num_heads=num_heads,
            dropout=dropout,
            batch_first=True,
        )
        self.norm = nn.LayerNorm(d_model * 2)
        self.head = nn.Sequential(
            nn.Linear(d_model * 2, d_model),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(d_model, num_classes),
        )

    def forward(
        self,
        text_emb: Tensor,
        image_emb: Tensor,
        aux_feats: Tensor,
        return_attn: bool = False,
    ) -> Tensor | tuple[Tensor, Any]:
        """Attend text query over [image, aux] memory tokens and emit logits [B, 2]."""
        q_text = self.text_proj(text_emb).unsqueeze(1)  # [B, 1, D]
        k_img = self.image_proj(image_emb).unsqueeze(1)  # [B, 1, D]
        k_aux = self.aux_proj(aux_feats).unsqueeze(1)  # [B, 1, D]
        memory = torch.cat([k_img, k_aux], dim=1)  # [B, 2, D]

        attended, attn_weights = self.cross_attn(q_text, memory, memory, need_weights=return_attn)
        fused = self.norm(torch.cat([q_text.squeeze(1), attended.squeeze(1)], dim=-1))
        logits = self.head(fused)
        if return_attn:
            return logits, attn_weights
        return logits
