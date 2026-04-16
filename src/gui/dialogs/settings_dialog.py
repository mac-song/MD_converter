"""全局设置对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QTabWidget, QWidget, QFormLayout,
    QLineEdit, QSpinBox, QComboBox, QCheckBox, QPushButton,
    QHBoxLayout, QDialogButtonBox
)

from ...core.task import FileExistsPolicy


class SettingsDialog(QDialog):
    """全局设置 — 4个Tab：基本、转换、日志、高级"""

    def __init__(self, config_manager, parent=None):
        super().__init__(parent)
        self.config = config_manager
        self.setWindowTitle("全局设置")
        self.setMinimumWidth(420)
        self.setMinimumHeight(320)
        self._init_ui()
        self._load_values()

    def _init_ui(self):
        layout = QVBoxLayout()

        self.tabs = QTabWidget()
        self.tabs.addTab(self._create_basic_tab(), "基本设置")
        self.tabs.addTab(self._create_conversion_tab(), "转换设置")
        self.tabs.addTab(self._create_log_tab(), "日志设置")
        self.tabs.addTab(self._create_advanced_tab(), "高级设置")
        layout.addWidget(self.tabs)

        # 按钮
        btn_layout = QHBoxLayout()
        reset_btn = QPushButton("恢复默认")
        reset_btn.clicked.connect(self._reset_defaults)
        btn_layout.addWidget(reset_btn)
        btn_layout.addStretch()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        btn_layout.addWidget(buttons)

        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def _create_basic_tab(self) -> QWidget:
        tab = QWidget()
        layout = QFormLayout()

        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("留空则输出到源文件目录")
        layout.addRow("默认输出目录:", self.output_dir_edit)

        self.restore_cb = QCheckBox("启动时恢复上次未完成任务")
        layout.addRow("", self.restore_cb)

        tab.setLayout(layout)
        return tab

    def _create_conversion_tab(self) -> QWidget:
        tab = QWidget()
        layout = QFormLayout()

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(10, 3600)
        self.timeout_spin.setSuffix(" 秒")
        layout.addRow("单任务超时:", self.timeout_spin)

        self.size_limit_spin = QSpinBox()
        self.size_limit_spin.setRange(0, 10000)
        self.size_limit_spin.setSpecialValueText("不限制")
        self.size_limit_spin.setSuffix(" MB")
        layout.addRow("文件大小上限:", self.size_limit_spin)

        self.default_policy = QComboBox()
        self.default_policy.addItems([p.value for p in FileExistsPolicy])
        layout.addRow("默认同名策略:", self.default_policy)

        self.default_parallel = QSpinBox()
        self.default_parallel.setRange(1, 10)
        layout.addRow("默认并行数:", self.default_parallel)

        tab.setLayout(layout)
        return tab

    def _create_log_tab(self) -> QWidget:
        tab = QWidget()
        layout = QFormLayout()

        self.debug_cb = QCheckBox("开启Debug日志（记录详细运行信息）")
        layout.addRow("", self.debug_cb)

        tab.setLayout(layout)
        return tab

    def _create_advanced_tab(self) -> QWidget:
        tab = QWidget()
        layout = QFormLayout()

        self.memory_spin = QSpinBox()
        self.memory_spin.setRange(0, 32000)
        self.memory_spin.setSpecialValueText("不限制")
        self.memory_spin.setSuffix(" MB")
        layout.addRow("内存占用阈值:", self.memory_spin)

        tab.setLayout(layout)
        return tab

    def _load_values(self):
        """从配置加载到界面"""
        self.output_dir_edit.setText(self.config.output_dir)
        self.restore_cb.setChecked(self.config.restore_tasks_on_startup)
        self.timeout_spin.setValue(self.config.per_task_timeout)
        self.size_limit_spin.setValue(self.config.file_size_limit_mb)
        self.default_policy.setCurrentText(self.config.file_exists_policy)
        self.default_parallel.setValue(self.config.max_parallel)
        self.debug_cb.setChecked(self.config.debug_log_enabled)
        self.memory_spin.setValue(self.config.getint("Advanced", "memory_threshold_mb", 0))

    def _save_and_accept(self):
        """保存并关闭"""
        self.config.output_dir = self.output_dir_edit.text()
        self.config.set("Advanced", "restore_tasks_on_startup", str(self.restore_cb.isChecked()).lower())
        self.config.per_task_timeout = self.timeout_spin.value()
        self.config.set("Conversion", "file_size_limit_mb", str(self.size_limit_spin.value()))
        self.config.file_exists_policy = self.default_policy.currentText()
        self.config.max_parallel = self.default_parallel.value()
        self.config.debug_log_enabled = self.debug_cb.isChecked()
        self.config.set("Advanced", "memory_threshold_mb", str(self.memory_spin.value()))
        self.config.save()
        self.accept()

    def _reset_defaults(self):
        """恢复默认值"""
        self.config.reset_defaults()
        self._load_values()
