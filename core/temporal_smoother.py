"""
时序一致性优化模块 - Temporal Consistency Smoother
解决问题: 视频流检测中的 Flicker（闪烁）效应
算法原理: 基于 ByteTrack ID 的滑动窗口投票策略

核心思想:
  对每个追踪目标 (Track ID) 维护一个 N 帧长的滑动窗口，
  记录窗口内每帧的检测类别。只有当某违规类别在窗口内
  出现次数超过投票阈值时，才确认该违规。这样可以：
  1. 消除单帧误检（一帧没检测到就闪烁消失的问题）
  2. 显著降低误报率（需要持续出现才触发告警）
  3. 标签显示更稳定（显示窗口内出现次数最多的类别）
"""
from collections import deque, Counter


class TrackSmoother:
    """
    单个追踪目标的时序平滑器。
    维护一个固定长度的帧检测结果滑动窗口。
    """
    def __init__(self, window_size: int = 5):
        self.window_size = window_size
        # 存储最近 N 帧的 class_id
        self.class_history: deque = deque(maxlen=window_size)

    def update(self, class_id: int) -> None:
        """记录当前帧的检测类别"""
        self.class_history.append(class_id)

    def get_stable_class(self) -> int | None:
        """
        返回窗口内出现最频繁的类别。
        如果窗口为空则返回 None。
        """
        if not self.class_history:
            return None
        return Counter(self.class_history).most_common(1)[0][0]

    def get_class_count(self, class_id: int) -> int:
        """返回指定类别在当前窗口内出现的次数"""
        return self.class_history.count(class_id)

    def is_violation_confirmed(self, violation_classes: list, min_votes: int = 3) -> bool:
        """
        判断违规是否确认（需在窗口内累计出现 min_votes 次）。

        Args:
            violation_classes: 违规类别 ID 列表
            min_votes: 确认所需的最少票数（默认 3/5 帧）

        Returns:
            True 表示违规已被时序平滑确认
        """
        if len(self.class_history) < min_votes:
            # 窗口还没填满时不误触
            return False
        violation_count = sum(
            1 for c in self.class_history if c in violation_classes
        )
        return violation_count >= min_votes

    def clear(self) -> None:
        """重置窗口（目标离开围栏区域时调用）"""
        self.class_history.clear()


class TemporalSmoother:
    """
    全局时序平滑管理器。
    统一管理画面中所有追踪目标的 TrackSmoother 实例。
    """
    def __init__(self, window_size: int = 5, min_votes: int = 3):
        """
        Args:
            window_size: 滑动窗口帧数（默认 5 帧）
            min_votes:   确认违规所需的最少帧数（默认 3 帧）
        """
        self.window_size = window_size
        self.min_votes = min_votes
        # track_id -> TrackSmoother
        self._trackers: dict[int, TrackSmoother] = {}

    def _get_or_create(self, track_id: int) -> TrackSmoother:
        if track_id not in self._trackers:
            self._trackers[track_id] = TrackSmoother(self.window_size)
        return self._trackers[track_id]

    def update(self, track_id: int, class_id: int) -> None:
        """更新指定 ID 目标的当前帧检测类别"""
        self._get_or_create(track_id).update(class_id)

    def get_stable_class(self, track_id: int) -> int | None:
        """获取稳定的（窗口内众数）检测类别"""
        if track_id not in self._trackers:
            return None
        return self._trackers[track_id].get_stable_class()

    def is_violation_confirmed(self, track_id: int, violation_classes: list) -> bool:
        """
        判断该 Track ID 的违规是否经过时序确认。
        避免单帧误检触发告警。
        """
        if track_id not in self._trackers:
            return False
        return self._trackers[track_id].is_violation_confirmed(
            violation_classes, self.min_votes
        )

    def reset_track(self, track_id: int) -> None:
        """目标离开区域时清空其窗口历史"""
        if track_id in self._trackers:
            self._trackers[track_id].clear()

    def cleanup_stale(self, active_ids: set) -> None:
        """
        清理不再活跃的 Track ID，防止内存无限增长。
        在每帧结束时传入当前帧中存活的所有 ID。
        """
        stale = [tid for tid in self._trackers if tid not in active_ids]
        for tid in stale:
            del self._trackers[tid]
