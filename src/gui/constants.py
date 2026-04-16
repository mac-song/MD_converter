"""GUI 常量定义 — 状态颜色、UI 字符串"""

from PyQt6.QtGui import QColor
from ..core.task import TaskStatus


# 状态 → 颜色映射
STATUS_COLORS = {
    TaskStatus.PENDING:   QColor(128, 128, 128),   # 灰色 - 待启动
    TaskStatus.QUEUING:   QColor(200, 160, 0),      # 暗黄 - 排队中
    TaskStatus.RUNNING:   QColor(50, 100, 200),     # 蓝色 - 转换中
    TaskStatus.COMPLETED: QColor(0, 160, 0),        # 绿色 - 转换成功
    TaskStatus.FAILED:    QColor(200, 50, 50),      # 红色 - 转换失败
    TaskStatus.CANCELLED: QColor(160, 160, 160),    # 浅灰 - 已取消
}

# 状态 → 背景色映射（用于表格行底色）
STATUS_BG_COLORS = {
    TaskStatus.PENDING:   None,
    TaskStatus.QUEUING:   QColor(255, 255, 220),
    TaskStatus.RUNNING:   QColor(230, 240, 255),
    TaskStatus.COMPLETED: QColor(230, 255, 230),
    TaskStatus.FAILED:    QColor(255, 230, 230),
    TaskStatus.CANCELLED: None,
}

# 任务列表列定义
TASK_TABLE_COLUMNS = [
    ("序号", 50),
    ("源文件名", 180),
    ("源文件路径", 250),
    ("输出路径", 250),
    ("文件大小", 80),
    ("状态", 80),
    ("进度", 90),
    ("错误信息", 200),
]

# 状态筛选下拉选项
STATUS_FILTER_OPTIONS = [
    ("全部", None),
    ("等待", TaskStatus.PENDING),
    ("排队中", TaskStatus.QUEUING),
    ("转换中", TaskStatus.RUNNING),
    ("转换成功", TaskStatus.COMPLETED),
    ("转换失败", TaskStatus.FAILED),
    ("已取消", TaskStatus.CANCELLED),
]
