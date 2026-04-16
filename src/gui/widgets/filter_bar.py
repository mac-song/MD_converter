"""状态筛选 + 文件名搜索 栏"""

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QComboBox, QLineEdit, QLabel
from PyQt6.QtCore import pyqtSignal

from ..constants import STATUS_FILTER_OPTIONS
from ...core.task import TaskStatus


class FilterBar(QWidget):
    """筛选栏：状态下拉 + 文件名搜索"""

    filter_changed = pyqtSignal()  # 筛选条件变化信号

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 2, 0, 2)

        layout.addWidget(QLabel("状态筛选:"))

        self.status_combo = QComboBox()
        for label, _ in STATUS_FILTER_OPTIONS:
            self.status_combo.addItem(label)
        self.status_combo.setFixedWidth(90)
        self.status_combo.currentIndexChanged.connect(self.filter_changed)
        layout.addWidget(self.status_combo)

        layout.addSpacing(10)

        layout.addWidget(QLabel("搜索:"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("输入文件名搜索...")
        self.search_edit.setFixedWidth(200)
        self.search_edit.textChanged.connect(self.filter_changed)
        layout.addWidget(self.search_edit)

        layout.addStretch()
        self.setLayout(layout)

    def get_status_filter(self) -> TaskStatus | None:
        """获取当前选中的状态过滤"""
        idx = self.status_combo.currentIndex()
        if 0 <= idx < len(STATUS_FILTER_OPTIONS):
            return STATUS_FILTER_OPTIONS[idx][1]
        return None

    def get_search_text(self) -> str:
        """获取搜索文本"""
        return self.search_edit.text()
