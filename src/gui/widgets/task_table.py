"""任务列表表格组件"""

from PyQt6.QtWidgets import (
    QTableWidget, QTableWidgetItem, QHeaderView, QProgressBar,
    QAbstractItemView, QApplication
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor

from ...core.task import Task, TaskStatus
from ...utils.file_utils import format_file_size
from ..constants import STATUS_COLORS, STATUS_BG_COLORS, TASK_TABLE_COLUMNS


class TaskTable(QTableWidget):
    """任务列表主区域 — 8列，支持多选、排序、颜色编码"""

    # 信号
    selection_or_focus = pyqtSignal()  # 选中变化或获得焦点

    def __init__(self, parent=None):
        super().__init__(parent)
        self._task_row_map = {}  # task_id → row index
        self._progress_widgets = {}  # task_id → QProgressBar
        self._init_ui()

    def _init_ui(self):
        col_count = len(TASK_TABLE_COLUMNS)
        self.setColumnCount(col_count)
        self.setHorizontalHeaderLabels([c[0] for c in TASK_TABLE_COLUMNS])

        # 列宽
        header = self.horizontalHeader()
        for i, (_, width) in enumerate(TASK_TABLE_COLUMNS):
            self.setColumnWidth(i, width)
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)

        # 选择模式
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        # 编辑禁止
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        # 交替行色
        self.setAlternatingRowColors(True)

        # 排序
        self.setSortingEnabled(False)  # 自己管理排序，避免与行号冲突

        # 文字换行
        self.setWordWrap(False)

        self.itemSelectionChanged.connect(self.selection_or_focus)

    def add_task(self, task: Task):
        """添加任务行"""
        row = self.rowCount()
        self.insertRow(row)
        self._task_row_map[task.id] = row

        # 序号
        self.setItem(row, 0, self._make_item(str(row + 1), task.id))
        # 源文件名
        self.setItem(row, 1, self._make_item(task.input_path.name, task.id))
        # 源文件路径
        self.setItem(row, 2, self._make_item(str(task.input_path.parent), task.id))
        # 输出路径
        self.setItem(row, 3, self._make_item(str(task.output_path), task.id))
        # 文件大小
        size_str = format_file_size(task.file_size)
        self.setItem(row, 4, self._make_item(size_str, task.id))
        # 状态
        self.setItem(row, 5, self._make_item(task.status.value, task.id))
        # 进度条
        progress_bar = QProgressBar()
        progress_bar.setRange(0, 100)
        progress_bar.setValue(0)
        progress_bar.setTextVisible(True)
        progress_bar.setFixedHeight(18)
        self.setCellWidget(row, 6, progress_bar)
        self._progress_widgets[task.id] = progress_bar
        # 错误信息
        self.setItem(row, 7, self._make_item("-", task.id))

        # 初始颜色
        self._update_row_color(row, task.status)

    def _make_item(self, text: str, task_id: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, task_id)
        return item

    def update_task(self, task_id: str, status: TaskStatus, progress: float,
                    error_msg: str = None):
        """更新任务行"""
        row = self._task_row_map.get(task_id)
        if row is None or row >= self.rowCount():
            return

        # 状态
        status_item = self.item(row, 5)
        if status_item:
            status_item.setText(status.value)

        # 进度
        if task_id in self._progress_widgets:
            pct = int(progress * 100)
            self._progress_widgets[task_id].setValue(pct)

        # 错误信息
        if error_msg is not None:
            err_item = self.item(row, 7)
            if err_item:
                display = error_msg[:100] + "..." if len(error_msg) > 100 else error_msg
                err_item.setText(display if error_msg else "-")
                err_item.setToolTip(error_msg)

        # 颜色
        self._update_row_color(row, status)

    def remove_task(self, task_id: str):
        """移除任务行"""
        row = self._task_row_map.pop(task_id, None)
        if row is None:
            return
        self.removeRow(row)
        self._progress_widgets.pop(task_id, None)
        # 重建行号映射
        self._rebuild_row_map()

    def clear_all(self):
        """清空所有行"""
        self.setRowCount(0)
        self._task_row_map.clear()
        self._progress_widgets.clear()

    def get_selected_task_ids(self) -> list:
        """获取选中行的 task_id 列表（去重）"""
        ids = set()
        for item in self.selectedItems():
            task_id = item.data(Qt.ItemDataRole.UserRole)
            if task_id:
                ids.add(task_id)
        return list(ids)

    def get_all_task_ids(self) -> list:
        """获取所有任务ID"""
        return list(self._task_row_map.keys())

    def apply_filter(self, status_filter: TaskStatus = None, search_text: str = ""):
        """按状态和搜索文本过滤显示"""
        search_lower = search_text.lower().strip()
        for row in range(self.rowCount()):
            # 获取该行的 task_id
            name_item = self.item(row, 1)
            status_item = self.item(row, 5)
            if not name_item or not status_item:
                continue

            filename = name_item.text().lower()
            status_text = status_item.text()

            # 状态匹配
            status_match = True
            if status_filter is not None:
                status_match = (status_text == status_filter.value)

            # 搜索匹配
            search_match = True
            if search_lower:
                search_match = search_lower in filename

            self.setRowHidden(row, not (status_match and search_match))

    def _update_row_color(self, row: int, status: TaskStatus):
        """更新行颜色"""
        color = STATUS_COLORS.get(status)
        bg_color = STATUS_BG_COLORS.get(status)

        for col in range(self.columnCount()):
            item = self.item(row, col)
            if item:
                if color:
                    item.setForeground(color)
                if bg_color:
                    item.setBackground(bg_color)
                else:
                    item.setBackground(QColor(255, 255, 255))

    def _rebuild_row_map(self):
        """重建行号映射（删除行后调用）"""
        self._task_row_map.clear()
        for row in range(self.rowCount()):
            item = self.item(row, 0)
            if item:
                task_id = item.data(Qt.ItemDataRole.UserRole)
                if task_id:
                    self._task_row_map[task_id] = row
            # 更新序号
            seq_item = self.item(row, 0)
            if seq_item:
                seq_item.setText(str(row + 1))
