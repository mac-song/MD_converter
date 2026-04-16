import uuid
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Batch:
    """批次 — 代表一次用户提交的任务组"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_time: datetime = field(default_factory=datetime.now)
    total_tasks: int = 0
    completed_count: int = 0
    failed_count: int = 0
    cancelled_count: int = 0
    finished: bool = False

    @property
    def finished_time(self) -> Optional[datetime]:
        return self._finished_time if hasattr(self, '_finished_time') else None

    def mark_completed(self):
        self.finished = True
        self._finished_time = datetime.now()

    @property
    def success_rate(self) -> float:
        if self.total_tasks == 0:
            return 0.0
        return self.completed_count / self.total_tasks * 100

    def summary(self) -> str:
        """生成批次摘要字符串"""
        elapsed = ""
        if self.finished_time:
            delta = (self.finished_time - self.created_time).total_seconds()
            elapsed = f" 耗时={delta:.1f}s"
        return (
            f"[批次 {self.id[:8]}] "
            f"时间={self.created_time.strftime('%Y-%m-%d %H:%M:%S')} "
            f"总数={self.total_tasks} "
            f"成功={self.completed_count} "
            f"失败={self.failed_count} "
            f"取消={self.cancelled_count}"
            f"{elapsed}"
        )
