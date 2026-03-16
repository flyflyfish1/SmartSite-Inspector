"""
CBAM: Convolutional Block Attention Module
论文: https://arxiv.org/abs/1807.06521

在昏暗/复杂场景下，通过通道注意力 + 空间注意力两阶段增强
让模型更聚焦于安全帽等关键目标，减少背景干扰。
"""
import torch
import torch.nn as nn


class ChannelAttention(nn.Module):
    """通道注意力：学习"看哪些特征通道"（What to see）"""
    def __init__(self, channels, reduction=16):
        super().__init__()
        mid = max(channels // reduction, 4)
        self.avg_pool = nn.AdaptiveAvgPool2d(1)
        self.max_pool = nn.AdaptiveMaxPool2d(1)
        # 共享 MLP
        self.mlp = nn.Sequential(
            nn.Conv2d(channels, mid, 1, bias=False),
            nn.ReLU(inplace=True),
            nn.Conv2d(mid, channels, 1, bias=False),
        )
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        avg_out = self.mlp(self.avg_pool(x))
        max_out = self.mlp(self.max_pool(x))
        return x * self.sigmoid(avg_out + max_out)


class SpatialAttention(nn.Module):
    """空间注意力：学习"看哪些位置"（Where to see）"""
    def __init__(self, kernel_size=7):
        super().__init__()
        self.conv = nn.Conv2d(2, 1, kernel_size, padding=kernel_size // 2, bias=False)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        avg_out = torch.mean(x, dim=1, keepdim=True)
        max_out, _ = torch.max(x, dim=1, keepdim=True)
        scale = self.sigmoid(self.conv(torch.cat([avg_out, max_out], dim=1)))
        return x * scale


class CBAM(nn.Module):
    """
    CBAM 注意力模块（兼容 ultralytics YAML 格式）
    用于 YOLOv8 的 Neck 层，增强复杂/昏暗场景下的目标检测能力。

    在 YAML 中使用: [from_layer, 1, CBAM, [channels, reduction, kernel_size]]
    例如: [-1, 1, CBAM, [128, 16, 7]]
    """
    def __init__(self, c1, reduction=16, kernel_size=7):
        super().__init__()
        self.channel_attn = ChannelAttention(c1, reduction)
        self.spatial_attn = SpatialAttention(kernel_size)

    def forward(self, x):
        x = self.channel_attn(x)
        x = self.spatial_attn(x)
        return x
