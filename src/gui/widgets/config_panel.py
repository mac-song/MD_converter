"""可折叠的全局配置快捷面板"""

from PyQt6.QtWidgets import (
    QGroupBox, QHBoxLayout, QVBoxLayout, QLineEdit, QPushButton,
    QComboBox, QSpinBox, QCheckBox, QFileDialog
)
from PyQt6.QtCore import pyqtSignal

from ...core.task import FileExistsPolicy


class ConfigPanel(QGroupBox):
    """全局配置快捷面板 — 输出路径、同名策略、并行数等"""

    # 信号：配置变更时发出
    config_changed = pyqtSignal()

    def __init__(self, config_manager, parent=None):
        super().__init__("全局配置", parent)
        self.config = config_manager
        self.setCheckable(True)  # 可折叠
        self.setChecked(True)    # 默认展开
        self.toggled.connect(self._on_toggled)
        self._init_ui()
        self._load_config()

    def _init_ui(self):
        layout = QHBoxLayout()
        layout.setContentsMargins(8, 8, 8, 8)

        # 输出路径
        layout.addWidget(self._create_output_dir_group())

        # 同名策略
        layout.addWidget(self._create_policy_group())

        # 最大并行数
        layout.addWidget(self._create_parallel_group())

        # 复选框组
        layout.addWidget(self._create_checkbox_group())

        layout.addStretch()
        self.setLayout(layout)

    def _create_output_dir_group(self):
        """输出路径组"""
        from PyQt6.QtWidgets import QWidget
        w = QWidget()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._label("输出路径:"))
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("同源目录（留空）")
        self.output_dir_edit.setFixedWidth(180)
        self.output_dir_edit.editingFinished.connect(self._on_config_changed)
        layout.addWidget(self.output_dir_edit)

        browse_btn = QPushButton("浏览")
        browse_btn.setFixedWidth(50)
        browse_btn.clicked.connect(self._browse_output_dir)
        layout.addWidget(browse_btn)

        w.setLayout(layout)
        return w

    def _create_policy_group(self):
        """同名策略组"""
        from PyQt6.QtWidgets import QWidget
        w = QWidget()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._label("同名策略:"))
        self.policy_combo = QComboBox()
        self.policy_combo.addItems([p.value for p in FileExistsPolicy])
        self.policy_combo.setFixedWidth(80)
        self.policy_combo.currentTextChanged.connect(self._on_config_changed)
        layout.addWidget(self.policy_combo)

        w.setLayout(layout)
        return w

    def _create_parallel_group(self):
        """并行数组"""
        from PyQt6.QtWidgets import QWidget
        w = QWidget()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._label("最大并行:"))
        self.parallel_spin = QSpinBox()
        self.parallel_spin.setRange(1, 10)
        self.parallel_spin.setFixedWidth(50)
        self.parallel_spin.valueChanged.connect(self._on_config_changed)
        layout.addWidget(self.parallel_spin)

        w.setLayout(layout)
        return w

    def _create_checkbox_group(self):
        """复选框组"""
        from PyQt6.QtWidgets import QWidget
        w = QWidget()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        self.recursive_cb = QCheckBox("递归子文件夹")
        self.recursive_cb.toggled.connect(self._on_config_changed)
        layout.addWidget(self.recursive_cb)

        self.debug_cb = QCheckBox("Debug日志")
        self.debug_cb.toggled.connect(self._on_config_changed)
        layout.addWidget(self.debug_cb)

        w.setLayout(layout)
        return w

    def _label(self, text):
        from PyQt6.QtWidgets import QLabel
        return QLabel(text)

    def _load_config(self):
        """从配置加载值"""
        self.output_dir_edit.setText(self.config.output_dir)
        self.policy_combo.setCurrentText(self.config.file_exists_policy)
        self.parallel_spin.setValue(self.config.max_parallel)
        self.recursive_cb.setChecked(self.config.recursive_scan)
        self.debug_cb.setChecked(self.config.debug_log_enabled)

    def _browse_output_dir(self):
        """选择输出目录"""
        dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if dir_path:
            self.output_dir_edit.setText(dir_path)
            self._on_config_changed()

    def _on_config_changed(self):
        """配置变更 → 保存到 config.ini 并发出信号"""
        self.config.output_dir = self.output_dir_edit.text()
        self.config.file_exists_policy = self.policy_combo.currentText()
        self.config.max_parallel = self.parallel_spin.value()
        self.config.recursive_scan = self.recursive_cb.isChecked()
        self.config.debug_log_enabled = self.debug_cb.isChecked()
        self.config.save()
        self.config_changed.emit()

    def _on_toggled(self, checked):
        """折叠/展开时隐藏/显示子控件"""
        for i in range(self.layout().count()):
            item = self.layout().itemAt(i)
            if item and item.widget():
                item.widget().setVisible(checked)

    # ---- 外部读取接口 ----

    @property
    def output_dir(self) -> str:
        return self.output_dir_edit.text().strip()

    @property
    def file_exists_policy(self) -> str:
        return self.policy_combo.currentText()

    @property
    def max_parallel(self) -> int:
        return self.parallel_spin.value()

    @property
    def recursive_scan(self) -> bool:
        return self.recursive_cb.isChecked()

    @property
    def debug_log_enabled(self) -> bool:
        return self.debug_cb.isChecked()
