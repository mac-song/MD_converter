"""
MarkItDown 批量转换工具 — PyQt6 主窗口

布局（自上而下）：
  菜单栏 → 工具栏 → 配置面板
  → 水平分割器:
      左: 筛选栏 + 任务列表
      右: 输出文件清单 + 日志面板
  → 状态栏
"""

import os
import time
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QMenuBar, QToolBar, QSplitter, QStatusBar,
    QFileDialog, QMessageBox, QApplication, QLabel
)
from PyQt6.QtCore import QTimer, QThread, pyqtSignal, Qt
from PyQt6.QtGui import QAction

from ..core.task import Task, TaskStatus, FileExistsPolicy
from ..core.task_queue import TaskQueue
from ..core.worker import Worker
from ..core.config_manager import ConfigManager
from ..core.supported_formats import SUPPORTED_EXTENSIONS, UNSUPPORTED_BUT_COMMON, get_file_type_filter_string
from ..utils.logger import syslog
from .widgets.config_panel import ConfigPanel
from .widgets.task_table import TaskTable
from .widgets.filter_bar import FilterBar
from .widgets.log_tabs import LogTabs
from .widgets.output_table import OutputTable
from .widgets.qt_log_handler import QtLogHandler
from .dialogs.settings_dialog import SettingsDialog


class FolderScanThread(QThread):
    """后台文件夹扫描线程"""
    scan_done = pyqtSignal(str, list, int, dict)  # folder, tasks, skipped_count, unsupported_hints
    scan_failed = pyqtSignal(str)

    def __init__(self, folder, output_dir, policy, recursive, existing_paths, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.output_dir = output_dir
        self.policy = policy
        self.recursive = recursive
        self.existing_paths = existing_paths

    def run(self):
        try:
            from ..core.supported_formats import UNSUPPORTED_BUT_COMMON
            folder_path = Path(self.folder)
            all_files = folder_path.rglob("*") if self.recursive else folder_path.glob("*")

            tasks = []
            skipped = 0
            unsupported_hints = {}
            for f in all_files:
                if not f.is_file():
                    continue
                ext = f.suffix.lower()
                if ext not in SUPPORTED_EXTENSIONS:
                    skipped += 1
                    if ext in UNSUPPORTED_BUT_COMMON:
                        unsupported_hints.setdefault(ext, []).append(f.name)
                    continue
                resolved = str(f.resolve())
                if resolved in self.existing_paths:
                    skipped += 1
                    continue

                task = Task(str(f), self.output_dir or None, file_exists_policy=self.policy)
                if self.policy == FileExistsPolicy.SKIP and task.output_path.exists():
                    continue
                tasks.append(task)

            self.scan_done.emit(self.folder, tasks, skipped, unsupported_hints)
        except Exception as e:
            self.scan_failed.emit(str(e))


class MainWindow(QMainWindow):
    """主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MarkItDown 批量转换工具")
        self.resize(1280, 780)

        # 核心组件
        self.config = ConfigManager()
        self.task_queue = TaskQueue(max_concurrent=self.config.max_parallel)
        self.worker = Worker(self.task_queue, max_workers=self.config.max_parallel)

        # 状态
        self._scan_thread = None
        self._progress_last_update = {}
        self._batch_id = None
        self._batch_total = 0
        self._batch_completed = 0
        self._batch_failed = 0

        # Worker 回调
        self.worker.on_task_started = self._on_task_started
        self.worker.on_task_progress = self._on_task_progress
        self.worker.on_task_completed = self._on_task_completed
        self.worker.on_task_failed = self._on_task_failed

        # 构建 UI
        self._init_ui()
        self._setup_log_handler()

        # 轮询定时器
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(50)
        self._poll_timer.timeout.connect(self._poll_worker)

        self._closing = False

    # ==================== UI 构建 ====================

    def _init_ui(self):
        central = QWidget()
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(2)

        # 工具栏
        self._create_toolbar()
        main_layout.addWidget(self._toolbar_widget)

        # 配置面板
        self.config_panel = ConfigPanel(self.config)
        self.config_panel.config_changed.connect(self._on_config_changed)
        main_layout.addWidget(self.config_panel)

        # ====== 水平分割器：左(任务+输出) | 右(日志) ======
        h_splitter = QSplitter(Qt.Orientation.Horizontal)

        # --- 左侧：竖分 — 上(筛选+任务列表) | 下(输出文件清单) ---
        left_splitter = QSplitter(Qt.Orientation.Vertical)

        # 左上：筛选栏 + 任务列表
        left_top = QWidget()
        left_top_layout = QVBoxLayout()
        left_top_layout.setContentsMargins(0, 0, 0, 0)
        left_top_layout.setSpacing(2)

        self.filter_bar = FilterBar()
        self.filter_bar.filter_changed.connect(self._apply_filter)
        left_top_layout.addWidget(self.filter_bar)

        self.task_table = TaskTable()
        self.task_table.selection_or_focus.connect(self._update_button_states)
        left_top_layout.addWidget(self.task_table)

        left_top.setLayout(left_top_layout)
        left_splitter.addWidget(left_top)

        # 左下：输出文件清单
        self.output_table = OutputTable()
        self.output_table.output_deleted.connect(self._on_output_delete)
        left_splitter.addWidget(self.output_table)

        left_splitter.setStretchFactor(0, 3)
        left_splitter.setStretchFactor(1, 2)

        h_splitter.addWidget(left_splitter)

        # --- 右侧：日志面板 ---
        self.log_tabs = LogTabs()
        h_splitter.addWidget(self.log_tabs)

        # 水平分割比例
        h_splitter.setStretchFactor(0, 3)
        h_splitter.setStretchFactor(1, 2)

        main_layout.addWidget(h_splitter)

        central.setLayout(main_layout)
        self.setCentralWidget(central)

        # 状态栏
        self._stats_label = QLabel("总计: 0 | 等待: 0 | 运行: 0 | 完成: 0 | 失败: 0")
        self.statusBar().addPermanentWidget(self._stats_label)

        # 菜单栏
        self._create_menu_bar()

        # 右键菜单
        self._setup_context_menu()

        # 初始按钮状态
        self._update_button_states()

    def _create_toolbar(self):
        """创建工具栏"""
        from PyQt6.QtWidgets import QToolBar as QTB
        self._toolbar_widget = QTB("主工具栏")
        self._toolbar_widget.setMovable(False)

        self.act_add_files = self._toolbar_widget.addAction("选择文件")
        self.act_add_files.triggered.connect(self.add_files)

        self.act_add_folder = self._toolbar_widget.addAction("选择文件夹")
        self.act_add_folder.triggered.connect(self.add_folder)

        self._toolbar_widget.addSeparator()

        self.act_start = self._toolbar_widget.addAction("启动选中")
        self.act_start.triggered.connect(self.start_selected)

        self.act_stop = self._toolbar_widget.addAction("停止选中")
        self.act_stop.triggered.connect(self.stop_selected)

        self._toolbar_widget.addSeparator()

        self.act_clear_success = self._toolbar_widget.addAction("清除成功任务")
        self.act_clear_success.triggered.connect(self.clear_success)

        self.act_clear_all = self._toolbar_widget.addAction("清空全部")
        self.act_clear_all.triggered.connect(self.clear_all)

    def _create_menu_bar(self):
        """创建菜单栏"""
        menubar = self.menuBar()

        file_menu = menubar.addMenu("文件(&F)")
        act = file_menu.addAction("选择文件(&O)")
        act.setShortcut("Ctrl+O")
        act.triggered.connect(self.add_files)
        act = file_menu.addAction("选择文件夹(&D)")
        act.setShortcut("Ctrl+Shift+O")
        act.triggered.connect(self.add_folder)
        file_menu.addSeparator()
        act = file_menu.addAction("退出(&X)")
        act.triggered.connect(self.close)

        settings_menu = menubar.addMenu("设置(&S)")
        act = settings_menu.addAction("全局设置(&S)")
        act.triggered.connect(self.show_settings)
        settings_menu.addSeparator()
        act = settings_menu.addAction("恢复默认设置(&R)")
        act.triggered.connect(self._reset_settings)

        log_menu = menubar.addMenu("日志(&L)")
        act = log_menu.addAction("开启/关闭系统日志(&T)")
        act.triggered.connect(self._toggle_syslog)
        act = log_menu.addAction("清空系统日志(&C)")
        act.triggered.connect(self.log_tabs.clear_sys_log)

        help_menu = menubar.addMenu("帮助(&H)")
        act = help_menu.addAction("关于(&A)")
        act.triggered.connect(self._show_about)

    def _setup_context_menu(self):
        from PyQt6.QtWidgets import QMenu
        self.task_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.task_table.customContextMenuRequested.connect(self._show_context_menu)

    def _setup_log_handler(self):
        self._qt_log_handler = QtLogHandler()
        self._qt_log_handler.log_signal.connect(self.log_tabs.append_sys_log)
        syslog._logger.addHandler(self._qt_log_handler)

    # ==================== 文件导入 ====================

    def add_files(self):
        filter_str = get_file_type_filter_string()
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择要转换的文件", "", filter_str
        )
        if files:
            self._add_file_paths(files)

    def add_folder(self):
        if self._scan_thread and self._scan_thread.isRunning():
            QMessageBox.warning(self, "警告", "正在扫描文件夹，请稍候")
            return

        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if not folder:
            return

        policy = self._get_policy()
        output_dir = self.config_panel.output_dir or None
        recursive = self.config_panel.recursive_scan

        existing = {str(t.input_path) for t in self.task_queue.get_all_tasks()}

        self._scan_thread = FolderScanThread(
            folder, output_dir, policy, recursive, existing
        )
        self._scan_thread.scan_done.connect(self._on_scan_done)
        self._scan_thread.scan_failed.connect(self._on_scan_failed)
        self._scan_thread.start()

        self.statusBar().showMessage(f"扫描文件夹: {Path(folder).name}...")

    def _add_file_paths(self, file_paths: list):
        policy = self._get_policy()
        output_dir = self.config_panel.output_dir or None
        tasks = []
        skipped = 0
        unsupported_hints = {}

        existing = {str(t.input_path) for t in self.task_queue.get_all_tasks()}

        for fp in file_paths:
            resolved = str(Path(fp).resolve())
            ext = Path(fp).suffix.lower()

            if resolved in existing:
                skipped += 1
                continue
            if ext not in SUPPORTED_EXTENSIONS:
                skipped += 1
                if ext in UNSUPPORTED_BUT_COMMON:
                    unsupported_hints.setdefault(ext, []).append(Path(fp).name)
                continue

            task = Task(fp, output_dir, file_exists_policy=policy)
            if policy == FileExistsPolicy.SKIP and task.output_path.exists():
                self.log_tabs.append_sys_log(f"[INFO] 跳过已存在文件: {Path(fp).name}")
                continue
            tasks.append(task)
            existing.add(resolved)

        if tasks:
            self.task_queue.add_tasks(tasks)
            for t in tasks:
                self.task_table.add_task(t)
            self.log_tabs.append_sys_log(f"[INFO] 添加了 {len(tasks)} 个任务")
        if skipped:
            self.log_tabs.append_sys_log(f"[INFO] 跳过 {skipped} 个文件（重复/不支持）")
        for ext, names in unsupported_hints.items():
            hint = UNSUPPORTED_BUT_COMMON[ext]
            preview = "、".join(names[:3])
            if len(names) > 3:
                preview += f" 等{len(names)}个文件"
            self.log_tabs.append_sys_log(f"[WARN] {hint}：{preview}")
        self._update_stats()

    def _on_scan_done(self, folder, tasks, skipped, unsupported_hints):
        if tasks:
            self.task_queue.add_tasks(tasks)
            for t in tasks:
                self.task_table.add_task(t)
        self.log_tabs.append_sys_log(
            f"[INFO] 文件夹扫描完成: {Path(folder).name}, "
            f"添加 {len(tasks)} 个, 跳过 {skipped} 个"
        )
        for ext, names in unsupported_hints.items():
            hint = UNSUPPORTED_BUT_COMMON.get(ext, f"{ext} 格式不支持")
            preview = "、".join(names[:3])
            if len(names) > 3:
                preview += f" 等{len(names)}个文件"
            self.log_tabs.append_sys_log(f"[WARN] {hint}：{preview}")
        self.statusBar().showMessage("就绪")
        self._update_stats()

    def _on_scan_failed(self, error):
        self.log_tabs.append_sys_log(f"[ERROR] 扫描文件夹失败: {error}")
        self.statusBar().showMessage("就绪")

    # ==================== 启动/停止 ====================

    def start_selected(self):
        pending_ids = self._get_selected_pending_ids()
        if not pending_ids:
            all_tasks = self.task_queue.get_all_tasks()
            pending_ids = [t.id for t in all_tasks if t.status == TaskStatus.PENDING]

        if not pending_ids:
            QMessageBox.information(self, "提示", "没有待启动的任务")
            return

        self.task_queue.max_concurrent = self.config_panel.max_parallel
        self.worker.max_workers = self.config_panel.max_parallel

        self.task_queue.disable_all_tasks_except(pending_ids)

        self._batch_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._batch_total = len(pending_ids)
        self._batch_completed = 0
        self._batch_failed = 0

        for tid in pending_ids:
            task = self.task_queue.get_task(tid)
            if task:
                task.batch_id = self._batch_id

        self.worker.start()
        self._poll_timer.start()

        self.log_tabs.append_sys_log(f"[INFO] 启动 {len(pending_ids)} 个任务 (批次: {self._batch_id})")
        self._update_button_states()
        self.statusBar().showMessage("正在转换...")

    def stop_selected(self):
        selected_ids = self.task_table.get_selected_task_ids()
        if not selected_ids:
            QMessageBox.information(self, "提示", "请先选中要停止的任务")
            return

        stopped = 0
        for task_id in selected_ids:
            task = self.task_queue.get_task(task_id)
            if not task or task.is_final_state():
                continue
            if task.status in (TaskStatus.PENDING, TaskStatus.QUEUING):
                self.task_queue.cancel_task(task_id)
                task.set_cancelled()
                self.task_table.update_task(task_id, task.status, task.progress)
                stopped += 1
            elif task.status == TaskStatus.RUNNING:
                if self.worker.cancel_task(task_id):
                    stopped += 1

        if stopped:
            self.log_tabs.append_sys_log(f"[INFO] 停止了 {stopped} 个任务")
        self._update_stats()
        self._update_button_states()

    # ==================== 清除操作 ====================

    def clear_success(self):
        to_remove = [t.id for t in self.task_queue.get_all_tasks() if t.status == TaskStatus.COMPLETED]
        if not to_remove:
            return
        for tid in to_remove:
            self.task_queue.remove_task(tid)
            self.task_table.remove_task(tid)
            self.output_table.remove_output(tid)
        self.log_tabs.append_sys_log(f"[INFO] 清除了 {len(to_remove)} 个成功任务")
        self._update_stats()
        self._update_button_states()

    def clear_all(self):
        if not self.task_queue.get_all_tasks():
            return
        reply = QMessageBox.question(
            self, "确认", "确定要清空全部任务吗？\n（运行中的任务将被强制停止）",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.worker.stop()
        self._poll_timer.stop()

        self.task_table.clear_all()
        self.output_table.clear_all()

        self.task_queue = TaskQueue(max_concurrent=self.config_panel.max_parallel)
        self.worker = Worker(self.task_queue, max_workers=self.config_panel.max_parallel)
        self.worker.on_task_started = self._on_task_started
        self.worker.on_task_progress = self._on_task_progress
        self.worker.on_task_completed = self._on_task_completed
        self.worker.on_task_failed = self._on_task_failed

        self.log_tabs.append_sys_log("[INFO] 已清空全部任务")
        self._update_stats()
        self._update_button_states()

    # ==================== Worker 事件回调 ====================

    def _on_task_started(self, task: Task):
        self.task_table.update_task(task.id, task.status, task.progress)
        self.log_tabs.append_sys_log(f"[INFO] 开始转换: {task.input_path.name}")
        self._update_stats()

    def _on_task_progress(self, task_id: str, progress: float):
        now = time.time()
        last = self._progress_last_update.get(task_id, 0)
        is_milestone = progress in (0.1, 0.3, 0.8, 1.0)
        if is_milestone or (now - last) >= 0.1:
            self._progress_last_update[task_id] = now
            task = self.task_queue.get_task(task_id)
            if task:
                self.task_table.update_task(task_id, task.status, progress)

    def _on_task_completed(self, task: Task):
        self.task_table.update_task(task.id, task.status, task.progress)
        self._progress_last_update.pop(task.id, None)
        self._batch_completed += 1

        # 添加到输出文件清单
        self.output_table.add_output(task.id, str(task.output_path))

        self.log_tabs.append_sys_log(
            f"[SUCCESS] {task.input_path.name} → {task.output_path.name}"
        )
        self._update_stats()
        self._update_button_states()
        self._check_batch_done()

    def _on_task_failed(self, task: Task, error: str):
        self.task_table.update_task(task.id, task.status, task.progress, error)
        self._progress_last_update.pop(task.id, None)
        self._batch_failed += 1
        self.log_tabs.append_sys_log(
            f"[FAILED] {task.input_path.name} — {error}"
        )
        self._update_stats()
        self._check_batch_done()

    # ==================== 输出文件操作 ====================

    def _on_output_delete(self, _):
        """用户点击输出面板的"删除文件"按钮"""
        selected = self.output_table.get_selected_task_ids()
        if not selected:
            return

        from PyQt6.QtWidgets import QMessageBox as MB
        reply = MB.question(
            self, "确认删除",
            f"确定要删除选中的 {len(selected)} 个输出文件吗？\n文件将从磁盘删除，对应任务也将移除。",
            MB.StandardButton.Yes | MB.StandardButton.No
        )
        if reply != MB.StandardButton.Yes:
            return

        for tid in selected:
            path = self.output_table.get_output_path(tid)
            # 从磁盘删除
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                    self.log_tabs.append_sys_log(f"[INFO] 已删除文件: {os.path.basename(path)}")
                except OSError as e:
                    self.log_tabs.append_sys_log(f"[ERROR] 删除失败: {os.path.basename(path)} — {e}")
            # 从任务队列和表格移除
            self.task_queue.remove_task(tid)
            self.task_table.remove_task(tid)
            self.output_table.remove_output(tid)

        self._update_stats()
        self._update_button_states()

    # ==================== 轮询 ====================

    def _poll_worker(self):
        self.worker.poll_events()
        if self.worker.running:
            self.worker._schedule_next_task()

        if self.worker.running and self.worker.get_active_task_count() == 0:
            elapsed = time.time() - self.worker._start_time if self.worker._start_time else 0
            if elapsed > 0.5 and self._no_more_executable_tasks():
                self._on_all_done()

    def _no_more_executable_tasks(self) -> bool:
        with self.task_queue.lock:
            for t in self.task_queue.tasks.values():
                if t.status == TaskStatus.PENDING and t.id in self.task_queue.enabled_tasks:
                    return False
            return True

    def _on_all_done(self):
        self.worker.running = False
        self._poll_timer.stop()
        self.task_queue.enable_all_tasks()

        self.statusBar().showMessage("转换完成")
        self.log_tabs.append_sys_log("[INFO] 所有任务转换完成")
        self._update_button_states()
        self._update_stats()
        self._write_batch_stats()

    def _check_batch_done(self):
        done = self._batch_completed + self._batch_failed
        if self._batch_total > 0 and done >= self._batch_total:
            self._write_batch_stats()

    def _write_batch_stats(self):
        if not self._batch_id:
            return
        from ..core.batch import Batch
        batch = Batch(id=self._batch_id, total_tasks=self._batch_total)
        batch.completed_count = self._batch_completed
        batch.failed_count = self._batch_failed
        batch.mark_completed()

        summary = batch.summary()
        self.log_tabs.append_stats(summary)

        try:
            from pathlib import Path as P
            log_dir = P(__file__).parent.parent.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / "task_stats.log", "a", encoding="utf-8") as f:
                f.write(summary + "\n")
        except OSError:
            pass

        self._batch_id = None

    # ==================== 右键菜单 ====================

    def _show_context_menu(self, pos):
        from PyQt6.QtWidgets import QMenu
        selected_ids = self.task_table.get_selected_task_ids()
        if not selected_ids:
            return

        menu = QMenu(self)

        has_pending = False
        has_running = False
        has_failed = False
        has_completed = False
        for tid in selected_ids:
            task = self.task_queue.get_task(tid)
            if not task:
                continue
            if task.status == TaskStatus.PENDING:
                has_pending = True
            elif task.status in (TaskStatus.RUNNING, TaskStatus.QUEUING):
                has_running = True
            elif task.status == TaskStatus.FAILED:
                has_failed = True
            elif task.status == TaskStatus.COMPLETED:
                has_completed = True

        if has_pending:
            act = menu.addAction("开始任务")
            act.triggered.connect(self.start_selected)

        if has_running:
            act = menu.addAction("停止任务")
            act.triggered.connect(self.stop_selected)

        if has_failed:
            act = menu.addAction("重试失败任务")
            act.triggered.connect(self._retry_failed)

        menu.addSeparator()

        if has_completed:
            act = menu.addAction("打开输出文件")
            act.triggered.connect(self._open_output_file)
            act = menu.addAction("打开输出目录")
            act.triggered.connect(self._open_output_dir)

        act = menu.addAction("打开源文件目录")
        act.triggered.connect(self._open_source_dir)

        menu.addSeparator()

        act = menu.addAction("删除任务")
        act.triggered.connect(self._delete_selected)

        menu.exec(self.task_table.viewport().mapToGlobal(pos))

    def _retry_failed(self):
        selected = self.task_table.get_selected_task_ids()
        count = 0
        for tid in selected:
            if self.task_queue.retry_task(tid):
                task = self.task_queue.get_task(tid)
                if task:
                    self.task_table.update_task(tid, task.status, task.progress, "")
                count += 1
        if count:
            self.log_tabs.append_sys_log(f"[INFO] 重试 {count} 个失败任务")
            self._update_stats()

    def _open_output_file(self):
        for tid in self.task_table.get_selected_task_ids():
            task = self.task_queue.get_task(tid)
            if task and task.status == TaskStatus.COMPLETED and task.output_path.exists():
                os.startfile(str(task.output_path))

    def _open_output_dir(self):
        for tid in self.task_table.get_selected_task_ids():
            task = self.task_queue.get_task(tid)
            if task and task.status == TaskStatus.COMPLETED:
                dir_path = str(task.output_path.parent)
                if os.path.exists(dir_path):
                    os.startfile(dir_path)

    def _open_source_dir(self):
        for tid in self.task_table.get_selected_task_ids():
            task = self.task_queue.get_task(tid)
            if task:
                dir_path = str(task.input_path.parent)
                if os.path.exists(dir_path):
                    os.startfile(dir_path)

    def _delete_selected(self):
        selected = self.task_table.get_selected_task_ids()
        if not selected:
            return
        reply = QMessageBox.question(
            self, "确认", f"确定要删除 {len(selected)} 个任务吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        for tid in selected:
            task = self.task_queue.get_task(tid)
            if not task:
                continue
            if task.is_final_state():
                self.task_queue.remove_task(tid)
                self.task_table.remove_task(tid)
                self.output_table.remove_output(tid)
            elif task.status == TaskStatus.PENDING:
                self.task_queue.cancel_task(tid)
                self.task_table.remove_task(tid)

        self._update_stats()
        self._update_button_states()

    # ==================== 筛选 ====================

    def _apply_filter(self):
        status = self.filter_bar.get_status_filter()
        text = self.filter_bar.get_search_text()
        self.task_table.apply_filter(status, text)

    # ==================== 设置 ====================

    def show_settings(self):
        dlg = SettingsDialog(self.config, self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            self._on_config_changed()
            self.log_tabs.append_sys_log("[INFO] 设置已更新")

    def _reset_settings(self):
        reply = QMessageBox.question(
            self, "确认", "确定要恢复默认设置吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.config.reset_defaults()
            self.config_panel._load_config()
            self.log_tabs.append_sys_log("[INFO] 已恢复默认设置")

    def _on_config_changed(self):
        self.task_queue.max_concurrent = self.config_panel.max_parallel
        self.worker.max_workers = self.config_panel.max_parallel
        if self.worker.running:
            self.worker._schedule_next_task()

    def _toggle_syslog(self):
        if syslog.enabled:
            syslog.disable()
            self.log_tabs.append_sys_log("[INFO] 系统日志已关闭")
        else:
            path = syslog.enable()
            self.log_tabs.append_sys_log(f"[INFO] 系统日志已开启 → {path}")

    # ==================== 辅助方法 ====================

    def _get_policy(self) -> FileExistsPolicy:
        text = self.config_panel.file_exists_policy
        for p in FileExistsPolicy:
            if p.value == text:
                return p
        return FileExistsPolicy.OVERWRITE

    def _get_selected_pending_ids(self) -> list:
        return [
            tid for tid in self.task_table.get_selected_task_ids()
            if (task := self.task_queue.get_task(tid)) and task.status == TaskStatus.PENDING
        ]

    def _update_stats(self):
        total = len(self.task_queue)
        pending = sum(1 for t in self.task_queue.get_all_tasks() if t.status == TaskStatus.PENDING)
        running = self.task_queue.get_running_count()
        completed = sum(1 for t in self.task_queue.get_all_tasks() if t.status == TaskStatus.COMPLETED)
        failed = sum(1 for t in self.task_queue.get_all_tasks() if t.status == TaskStatus.FAILED)
        self._stats_label.setText(
            f"总计: {total} | 等待: {pending} | 运行: {running} | 完成: {completed} | 失败: {failed}"
        )

    def _update_button_states(self):
        has_tasks = len(self.task_queue) > 0
        has_selected = len(self.task_table.get_selected_task_ids()) > 0
        is_running = self.worker.running
        has_success = any(
            t.status == TaskStatus.COMPLETED for t in self.task_queue.get_all_tasks()
        )

        self.act_start.setEnabled(has_tasks and not is_running)
        self.act_stop.setEnabled(has_selected and is_running)
        self.act_clear_success.setEnabled(has_success)
        self.act_clear_all.setEnabled(has_tasks)

    def _show_about(self):
        QMessageBox.about(
            self, "关于",
            "MarkItDown 批量转换工具\n\n"
            "版本: 2.0.0\n"
            "基于 markitdown 和 PyQt6\n"
            "支持格式: PDF, DOCX, PPTX, XLSX, TXT, HTML 等"
        )

    # ==================== 关闭 ====================

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return

        if self.worker.running:
            reply = QMessageBox.question(
                self, "确认退出",
                "有任务正在运行，确定要退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        self._closing = True
        self._poll_timer.stop()
        self.worker.stop()
        self.worker.shutdown()
        syslog.disable()
        event.accept()


def main():
    import sys
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
