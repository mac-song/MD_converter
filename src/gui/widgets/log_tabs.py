"""双Tab日志面板 — 系统日志 + 任务统计"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QTabWidget, QPlainTextEdit, QHBoxLayout,
    QPushButton, QCheckBox, QLabel
)
from PyQt6.QtCore import Qt
from datetime import datetime


class LogTabs(QWidget):
    """底部日志面板：系统运行日志 + 任务结果统计"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        self.tabs = QTabWidget()

        # 系统日志 Tab
        self.sys_log_tab = self._create_sys_log_tab()
        self.tabs.addTab(self.sys_log_tab, "系统运行日志")

        # 任务统计 Tab
        self.stats_tab = self._create_stats_tab()
        self.tabs.addTab(self.stats_tab, "任务结果统计")

        layout.addWidget(self.tabs)
        self.setLayout(layout)

    def _create_sys_log_tab(self) -> QWidget:
        """创建系统日志 Tab"""
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(4, 4, 4, 4)

        # 工具栏
        toolbar = QHBoxLayout()
        self.auto_scroll_cb = QCheckBox("自动滚动")
        self.auto_scroll_cb.setChecked(True)
        toolbar.addWidget(self.auto_scroll_cb)

        self.level_filter = QComboBox_wrap()
        self.level_filter.addItem("全部")
        self.level_filter.addItem("INFO+")
        self.level_filter.addItem("WARNING+")
        self.level_filter.addItem("ERROR")
        toolbar.addWidget(self.level_filter)

        toolbar.addStretch()

        clear_btn = QPushButton("清除")
        clear_btn.setFixedWidth(50)
        clear_btn.clicked.connect(self.clear_sys_log)
        toolbar.addWidget(clear_btn)

        layout.addLayout(toolbar)

        # 日志文本区
        self.sys_log_text = QPlainTextEdit()
        self.sys_log_text.setReadOnly(True)
        self.sys_log_text.setMaximumBlockCount(2000)
        font = self.sys_log_text.font()
        font.setFamily("Consolas")
        font.setPointSize(9)
        self.sys_log_text.setFont(font)
        layout.addWidget(self.sys_log_text)

        widget.setLayout(layout)
        return widget

    def _create_stats_tab(self) -> QWidget:
        """创建任务统计 Tab"""
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(4, 4, 4, 4)

        self.stats_text = QPlainTextEdit()
        self.stats_text.setReadOnly(True)
        font = self.stats_text.font()
        font.setFamily("Consolas")
        font.setPointSize(9)
        self.stats_text.setFont(font)
        layout.addWidget(self.stats_text)

        widget.setLayout(layout)
        return widget

    # ---- 系统日志操作 ----

    def append_sys_log(self, message: str):
        """追加系统日志"""
        self.sys_log_text.appendPlainText(message)
        if self.auto_scroll_cb.isChecked():
            sb = self.sys_log_text.verticalScrollBar()
            sb.setValue(sb.maximum())

    def clear_sys_log(self):
        """清除系统日志"""
        self.sys_log_text.clear()

    # ---- 任务统计操作 ----

    def append_stats(self, message: str):
        """追加统计信息"""
        self.stats_text.appendPlainText(message)
        sb = self.stats_text.verticalScrollBar()
        sb.setValue(sb.maximum())


# QComboBox wrapper（避免直接用 QComboBox 需要额外 import）
from PyQt6.QtWidgets import QComboBox as QComboBox_wrap  # noqa: E402
