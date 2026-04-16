"""已生成的 MD 文件清单表格组件"""

import os
import zipfile
from datetime import datetime

from PyQt6.QtWidgets import (
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QGroupBox, QVBoxLayout, QHBoxLayout, QPushButton, QFileDialog,
    QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal

from ...utils.file_utils import format_file_size


# 输出文件清单列定义
OUTPUT_TABLE_COLUMNS = [
    ("文件名", 160),
    ("输出路径", 260),
    ("大小", 70),
]


class OutputTable(QGroupBox):
    """已生成的 MD 文件清单 — 支持打开、打开目录、删除、导出ZIP"""

    output_deleted = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__("输出文件", parent)
        self._task_row_map = {}
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        # 工具栏
        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)

        self.btn_open = QPushButton("打开文件")
        self.btn_open.setFixedHeight(24)
        self.btn_open.clicked.connect(self._open_selected)
        toolbar.addWidget(self.btn_open)

        self.btn_open_dir = QPushButton("打开目录")
        self.btn_open_dir.setFixedHeight(24)
        self.btn_open_dir.clicked.connect(self._open_dir_selected)
        toolbar.addWidget(self.btn_open_dir)

        self.btn_export = QPushButton("导出ZIP")
        self.btn_export.setFixedHeight(24)
        self.btn_export.clicked.connect(self._export_zip)
        toolbar.addWidget(self.btn_export)

        self.btn_delete = QPushButton("删除文件")
        self.btn_delete.setFixedHeight(24)
        self.btn_delete.clicked.connect(self._delete_selected)
        toolbar.addWidget(self.btn_delete)

        toolbar.addStretch()

        self.count_label = QLabel_wrap("0 个文件")
        toolbar.addWidget(self.count_label)

        layout.addLayout(toolbar)

        # 表格
        self.table = QTableWidget()
        self.table.setColumnCount(len(OUTPUT_TABLE_COLUMNS))
        self.table.setHorizontalHeaderLabels([c[0] for c in OUTPUT_TABLE_COLUMNS])

        header = self.table.horizontalHeader()
        for i, (_, width) in enumerate(OUTPUT_TABLE_COLUMNS):
            self.table.setColumnWidth(i, width)
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)

        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)

        self.table.doubleClicked.connect(self._open_selected)

        layout.addWidget(self.table)
        self.setLayout(layout)

        self._update_count()
        self._update_buttons()

        self.table.itemSelectionChanged.connect(self._update_buttons)

    def add_output(self, task_id: str, output_path: str):
        """添加一个输出文件记录"""
        if task_id in self._task_row_map:
            self._update_output(task_id, output_path)
            return

        row = self.table.rowCount()
        self.table.insertRow(row)
        self._task_row_map[task_id] = row

        name = os.path.basename(output_path)
        self.table.setItem(row, 0, self._make_item(name, task_id))

        dir_path = os.path.dirname(output_path)
        self.table.setItem(row, 1, self._make_item(dir_path, task_id))

        size = "—"
        if os.path.exists(output_path):
            try:
                size = format_file_size(os.path.getsize(output_path))
            except OSError:
                pass
        self.table.setItem(row, 2, self._make_item(size, task_id))

        self._update_count()
        self._update_buttons()

    def _update_output(self, task_id: str, output_path: str):
        row = self._task_row_map.get(task_id)
        if row is None:
            return
        size = "—"
        if os.path.exists(output_path):
            try:
                size = format_file_size(os.path.getsize(output_path))
            except OSError:
                pass
        item = self.table.item(row, 2)
        if item:
            item.setText(size)

    def remove_output(self, task_id: str):
        row = self._task_row_map.pop(task_id, None)
        if row is None:
            return
        self.table.removeRow(row)
        self._rebuild_map()
        self._update_count()
        self._update_buttons()

    def clear_all(self):
        self.table.setRowCount(0)
        self._task_row_map.clear()
        self._update_count()
        self._update_buttons()

    def get_selected_task_ids(self) -> list:
        ids = set()
        for item in self.table.selectedItems():
            tid = item.data(Qt.ItemDataRole.UserRole)
            if tid:
                ids.add(tid)
        return list(ids)

    def get_all_task_ids(self) -> list:
        return list(self._task_row_map.keys())

    def get_output_path(self, task_id: str) -> str | None:
        row = self._task_row_map.get(task_id)
        if row is None:
            return None
        name_item = self.table.item(row, 0)
        dir_item = self.table.item(row, 1)
        if name_item and dir_item:
            return os.path.join(dir_item.text(), name_item.text())
        return None

    # ---- 内部方法 ----

    def _make_item(self, text, task_id):
        item = QTableWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, task_id)
        return item

    def _rebuild_map(self):
        self._task_row_map.clear()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item:
                tid = item.data(Qt.ItemDataRole.UserRole)
                if tid:
                    self._task_row_map[tid] = row

    def _update_count(self):
        self.count_label.setText(f"{self.table.rowCount()} 个文件")

    def _update_buttons(self):
        has_sel = len(self.get_selected_task_ids()) > 0
        has_any = self.table.rowCount() > 0
        self.btn_open.setEnabled(has_sel)
        self.btn_open_dir.setEnabled(has_sel)
        self.btn_export.setEnabled(has_any)
        self.btn_delete.setEnabled(has_sel)

    def _open_selected(self):
        for tid in self.get_selected_task_ids():
            path = self.get_output_path(tid)
            if path and os.path.exists(path):
                os.startfile(path)

    def _open_dir_selected(self):
        for tid in self.get_selected_task_ids():
            path = self.get_output_path(tid)
            if path:
                dir_path = os.path.dirname(path)
                if os.path.exists(dir_path):
                    os.startfile(dir_path)

    def _delete_selected(self):
        self.output_deleted.emit("")

    def _export_zip(self):
        """导出选中的MD文件为ZIP包（无选中则导出全部）"""
        # 确定要导出的任务列表
        selected_ids = self.get_selected_task_ids()
        if selected_ids:
            export_ids = selected_ids
        else:
            export_ids = self.get_all_task_ids()

        if not export_ids:
            return

        # 收集存在的文件
        file_list = []  # [(filename, full_path), ...]
        missing = []
        for tid in export_ids:
            path = self.get_output_path(tid)
            if path and os.path.exists(path):
                file_list.append((os.path.basename(path), path))
            elif path:
                missing.append(os.path.basename(path))

        if not file_list:
            QMessageBox.warning(self, "导出失败", "没有可导出的文件")
            return

        # 选择保存位置
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"markitdown_output_{timestamp}.zip"
        save_path, _ = QFileDialog.getSaveFileName(
            self, "导出ZIP", default_name, "ZIP文件 (*.zip)"
        )
        if not save_path:
            return

        try:
            with zipfile.ZipFile(save_path, "w", zipfile.ZIP_DEFLATED) as zf:
                # 写入文件清单 index.txt
                index_lines = []
                index_lines.append(f"MarkItDown 转换输出清单")
                index_lines.append(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                index_lines.append(f"文件数量: {len(file_list)}")
                index_lines.append("")
                for i, (name, _) in enumerate(file_list, 1):
                    index_lines.append(f"  {i}. {name}")
                if missing:
                    index_lines.append("")
                    index_lines.append(f"以下 {len(missing)} 个文件不存在，未包含:")
                    for m in missing:
                        index_lines.append(f"  - {m}")

                zf.writestr("index.txt", "\n".join(index_lines), compress_type=zipfile.ZIP_DEFLATED)

                # 写入MD文件
                for name, full_path in file_list:
                    zf.write(full_path, name)

            size_mb = os.path.getsize(save_path) / (1024 * 1024)
            QMessageBox.information(
                self, "导出成功",
                f"已导出 {len(file_list)} 个文件\n"
                f"保存位置: {save_path}\n"
                f"文件大小: {size_mb:.1f} MB"
            )
        except Exception as e:
            QMessageBox.critical(self, "导出失败", f"导出ZIP时出错:\n{e}")


# 避免循环导入
from PyQt6.QtWidgets import QLabel as QLabel_wrap
