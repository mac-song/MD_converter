import uuid
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


class FileExistsPolicy(Enum):
    """文件存在时的处理策略"""
    OVERWRITE = "覆盖"  # 直接覆盖已存在的文件
    RENAME = "重命名"  # 创建带序号的新文件
    SKIP = "跳过"  # 跳过该文件，不进行转换


class TaskStatus(Enum):
    """任务状态枚举"""
    PENDING = "等待"
    QUEUING = "排队中"
    RUNNING = "转换中"
    COMPLETED = "完成"
    FAILED = "失败"
    CANCELLED = "取消"


class Task:
    """转换任务类"""

    def __init__(self, input_path: str, output_dir: Optional[str] = None,
                 file_exists_policy: FileExistsPolicy = FileExistsPolicy.OVERWRITE,
                 batch_id: Optional[str] = None):
        """
        初始化任务

        Args:
            input_path: 输入文件路径
            output_dir: 输出目录（如为None，则输出到输入文件所在目录）
            file_exists_policy: 文件存在时的处理策略
            batch_id: 所属批次ID
        """
        self.id = str(uuid.uuid4())
        self.input_path = Path(input_path).resolve()
        self.file_exists_policy = file_exists_policy
        self.output_path = self._generate_output_path(output_dir)
        self.status = TaskStatus.PENDING
        self.progress = 0.0  # 0.0 到 1.0
        self.error_message = None
        self.created_time = datetime.now()
        self.started_time: Optional[datetime] = None
        self.completed_time: Optional[datetime] = None
        self.batch_id = batch_id

    def _generate_output_path(self, output_dir: Optional[str]) -> Path:
        """生成输出文件路径"""
        if output_dir:
            output_dir = Path(output_dir).resolve()
        else:
            output_dir = self.input_path.parent

        output_dir.mkdir(parents=True, exist_ok=True)

        # 保留原文件名，扩展名改为 .md
        stem = self.input_path.stem
        base_path = output_dir / f"{stem}.md"

        # 根据策略处理文件存在情况
        if not base_path.exists():
            return base_path

        if self.file_exists_policy == FileExistsPolicy.OVERWRITE:
            return base_path
        elif self.file_exists_policy == FileExistsPolicy.RENAME:
            return self._generate_unique_output_path(base_path)
        elif self.file_exists_policy == FileExistsPolicy.SKIP:
            # 对于跳过策略，仍然返回原路径，但会在转换时检查
            return base_path
        else:
            return base_path

    def _generate_unique_output_path(self, base_path: Path) -> Path:
        """生成唯一的输出文件路径（添加序号）"""
        if not base_path.exists():
            return base_path

        directory = base_path.parent
        stem = base_path.stem
        extension = base_path.suffix

        counter = 1
        while True:
            new_path = directory / f"{stem}_{counter}{extension}"
            if not new_path.exists():
                return new_path
            counter += 1

    @property
    def file_size(self) -> int:
        """获取源文件大小（字节）"""
        try:
            return self.input_path.stat().st_size
        except OSError:
            return 0

    @property
    def elapsed_time(self) -> Optional[float]:
        """获取转换耗时（秒）"""
        if self.started_time and self.completed_time:
            return (self.completed_time - self.started_time).total_seconds()
        return None

    def update_progress(self, progress: float) -> None:
        """更新进度"""
        self.progress = max(0.0, min(1.0, progress))

    def set_queuing(self) -> None:
        """设置为排队状态"""
        self.status = TaskStatus.QUEUING

    def set_running(self) -> None:
        """设置为运行状态"""
        self.status = TaskStatus.RUNNING
        self.progress = 0.0
        self.started_time = datetime.now()

    def set_completed(self) -> None:
        """设置为完成状态"""
        self.status = TaskStatus.COMPLETED
        self.progress = 1.0
        self.completed_time = datetime.now()

    def set_failed(self, error_message: str) -> None:
        """设置为失败状态"""
        self.status = TaskStatus.FAILED
        self.error_message = error_message
        self.completed_time = datetime.now()

    def set_cancelled(self) -> None:
        """设置为取消状态"""
        self.status = TaskStatus.CANCELLED
        self.completed_time = datetime.now()

    def reset_to_pending(self) -> None:
        """重置为待启动状态（用于重试）"""
        self.status = TaskStatus.PENDING
        self.progress = 0.0
        self.error_message = None
        self.started_time = None
        self.completed_time = None

    def is_final_state(self) -> bool:
        """是否为最终状态（不再变化）"""
        return self.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)

    def __repr__(self) -> str:
        return f"Task(id={self.id}, input={self.input_path.name}, status={self.status.value})"
