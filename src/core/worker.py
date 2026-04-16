"""
工作线程/进程管理器

支持两种后端：
- multiprocessing (默认): 进程级隔离，单任务崩溃不影响主程序
- ThreadPoolExecutor (fallback): 线程池模式，兼容性更好

公开接口保持一致，GUI 无需关心后端实现。
"""

import multiprocessing
import queue as stdlib_queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, Future, CancelledError
from typing import Dict, Optional

from .task import Task, TaskStatus, FileExistsPolicy
from .task_queue import TaskQueue
from .converter import Converter, ConversionError
from ..utils.logger import syslog

# 是否使用多进程模式（出问题可切回线程池）
USE_MULTIPROCESSING = True


# ---- 多进程工作函数 ----

def _process_worker(task_info: dict, result_queue: multiprocessing.Queue):
    """工作进程入口函数 — 在独立进程中执行转换

    Args:
        task_info: {"task_id", "input_path", "output_path", "file_exists_policy"}
        result_queue: 主进程接收结果的队列
    """
    task_id = task_info["task_id"]
    input_path = task_info["input_path"]
    output_path = task_info["output_path"]
    policy = task_info.get("file_exists_policy", "覆盖")

    try:
        # 进程内自行创建 MarkItDown 实例（天然隔离）
        from .converter import Converter
        converter = Converter()

        # 检查 SKIP 策略
        from pathlib import Path
        if policy == "跳过" and Path(output_path).exists():
            result_queue.put({"type": "completed", "task_id": task_id})
            return

        def progress_cb(p):
            result_queue.put({"type": "progress", "task_id": task_id, "progress": p})

        result_queue.put({"type": "started", "task_id": task_id})
        converter.convert(input_path, output_path, progress_callback=progress_cb)
        result_queue.put({"type": "completed", "task_id": task_id})

    except ConversionError as e:
        result_queue.put({"type": "failed", "task_id": task_id, "error": str(e)})
    except Exception as e:
        result_queue.put({"type": "failed", "task_id": task_id, "error": f"未知错误: {e}"})


class Worker:
    """工作管理器 — 对外统一接口，内部根据 USE_MULTIPROCESSING 选择后端"""

    def __init__(self, task_queue: TaskQueue, max_workers: int = 3):
        self.task_queue = task_queue
        self.max_workers = max_workers
        self.running = False
        self.lock = threading.RLock()

        # 统一事件队列：工作后端写入，主线程读取
        self._event_queue: stdlib_queue.Queue = stdlib_queue.Queue()

        # 回调函数
        self.on_task_started = None
        self.on_task_progress = None
        self.on_task_completed = None
        self.on_task_failed = None

        # 防止完成检测竞态
        self._start_time = 0.0

        if USE_MULTIPROCESSING:
            self._init_multiprocessing()
        else:
            self._init_threadpool()

    def _init_multiprocessing(self):
        """初始化多进程后端"""
        self._active_processes: Dict[str, dict] = {}  # task_id -> {"process", "result_queue", "start_time"}
        self._timeout = 300  # 默认5分钟超时

    def _init_threadpool(self):
        """初始化线程池后端"""
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers)
        self.futures: Dict[str, Future] = {}

    # ---- 事件系统 ----

    def _emit_event(self, event_type: str, **data):
        """后端调用：将事件放入队列"""
        self._event_queue.put((event_type, data))

    def poll_events(self):
        """主线程调用：消费所有待处理事件并触发回调"""
        if USE_MULTIPROCESSING:
            self._poll_multiprocessing_events()
        # 处理统一事件队列
        while True:
            try:
                event_type, data = self._event_queue.get_nowait()
            except stdlib_queue.Empty:
                break

            if event_type == "started" and self.on_task_started:
                self.on_task_started(data["task"])
            elif event_type == "progress" and self.on_task_progress:
                self.on_task_progress(data["task_id"], data["progress"])
            elif event_type == "completed" and self.on_task_completed:
                self.on_task_completed(data["task"])
            elif event_type == "failed" and self.on_task_failed:
                self.on_task_failed(data["task"], data["error"])

    def _poll_multiprocessing_events(self):
        """轮询所有活动进程的结果队列"""
        if not USE_MULTIPROCESSING:
            return

        finished_task_ids = []

        for task_id, info in list(self._active_processes.items()):
            result_queue = info["result_queue"]
            process = info["process"]

            # 读取所有可用消息
            while True:
                try:
                    msg = result_queue.get_nowait()
                except stdlib_queue.Empty:
                    break

                msg_type = msg["type"]
                task = self.task_queue.get_task(task_id)
                if not task:
                    continue

                if msg_type == "started":
                    task.set_running()
                    self._emit_event("started", task=task)

                elif msg_type == "progress":
                    self._emit_event("progress", task_id=task_id, progress=msg["progress"])

                elif msg_type == "completed":
                    task.set_completed()
                    finished_task_ids.append(task_id)
                    self._emit_event("completed", task=task)

                elif msg_type == "failed":
                    task.set_failed(msg.get("error", "未知错误"))
                    finished_task_ids.append(task_id)
                    self._emit_event("failed", task=task, error=msg.get("error", ""))

            # 超时检测
            if task_id not in finished_task_ids:
                elapsed = time.time() - info["start_time"]
                if elapsed > self._timeout:
                    syslog.warning(f"[Worker] 任务超时 ({self._timeout}s): {task_id[:8]}...")
                    self._terminate_process(task_id)
                    task = self.task_queue.get_task(task_id)
                    if task:
                        task.set_failed(f"转换超时（{self._timeout}秒）")
                        self._emit_event("failed", task=task, error=task.error_message)
                    finished_task_ids.append(task_id)

            # 进程已结束但未收到完成消息
            if task_id not in finished_task_ids and not process.is_alive():
                finished_task_ids.append(task_id)
                task = self.task_queue.get_task(task_id)
                if task and not task.is_final_state():
                    task.set_failed("工作进程异常退出")
                    self._emit_event("failed", task=task, error=task.error_message)

        # 清理已完成的进程
        for task_id in finished_task_ids:
            info = self._active_processes.pop(task_id, None)
            if info:
                p = info["process"]
                if p.is_alive():
                    p.terminate()
                p.join(timeout=1)
                self.task_queue.task_completed(task_id)

    def _terminate_process(self, task_id: str):
        """强制终止进程"""
        info = self._active_processes.get(task_id)
        if info and info["process"].is_alive():
            info["process"].terminate()
            info["process"].join(timeout=3)

    # ---- 启停控制 ----

    def start(self):
        """开始处理任务"""
        with self.lock:
            if self.running:
                return
            self.running = True
            self._start_time = time.time()
            if not USE_MULTIPROCESSING:
                # 重建 executor（可能被 shutdown 过）
                self.executor = ThreadPoolExecutor(max_workers=self.max_workers)
            syslog.info(f"[Worker] 启动, max_workers={self.max_workers}")

        self._schedule_next_task()

    def stop(self):
        """停止所有任务"""
        with self.lock:
            self.running = False

            if USE_MULTIPROCESSING:
                for task_id in list(self._active_processes.keys()):
                    self._terminate_process(task_id)
                    task = self.task_queue.get_task(task_id)
                    if task and not task.is_final_state():
                        task.set_cancelled()
                    self.task_queue.task_completed(task_id)
                self._active_processes.clear()
            else:
                cancelled = 0
                for task_id, future in list(self.futures.items()):
                    if not future.done():
                        future.cancel()
                        cancelled += 1
                syslog.info(f"[Worker] 停止, 取消了 {cancelled} 个未开始的future")

            syslog.info("[Worker] 已停止")

    # ---- 调度 ----

    def _schedule_next_task(self):
        """调度下一个任务（仅主线程调用）"""
        if not self.running:
            return

        with self.lock:
            if USE_MULTIPROCESSING:
                active_count = len(self._active_processes)
            else:
                active_count = len(self.futures)

            if active_count >= self.max_workers:
                return

            task = self.task_queue.get_next_task()
            if not task:
                return

            task.set_queuing()
            self.task_queue.mark_running(task.id)

            if USE_MULTIPROCESSING:
                self._submit_process(task)
            else:
                self._submit_thread(task)

            syslog.debug(f"[Worker] 调度任务: {task.input_path.name}")

    def _submit_process(self, task: Task):
        """提交任务到独立进程"""
        task_info = {
            "task_id": task.id,
            "input_path": str(task.input_path),
            "output_path": str(task.output_path),
            "file_exists_policy": task.file_exists_policy.value,
        }
        result_queue = multiprocessing.Queue()
        process = multiprocessing.Process(
            target=_process_worker,
            args=(task_info, result_queue),
            daemon=True,
            name=f"worker-{task.input_path.name[:20]}"
        )
        process.start()
        self._active_processes[task.id] = {
            "process": process,
            "result_queue": result_queue,
            "start_time": time.time(),
        }

    def _submit_thread(self, task: Task):
        """提交任务到线程池"""
        task.set_running()
        self._emit_event("started", task=task)

        future = self.executor.submit(self._process_task_thread, task)
        self.futures[task.id] = future
        future.add_done_callback(lambda f, tid=task.id: self._task_done_callback(tid, f))

    # ---- 线程池后端的任务处理 ----

    def _process_task_thread(self, task: Task):
        """线程池模式：处理单个任务"""
        try:
            if task.file_exists_policy == FileExistsPolicy.SKIP and task.output_path.exists():
                task.set_completed()
                self._emit_event("progress", task_id=task.id, progress=1.0)
                return

            def progress_callback(progress: float):
                self._emit_event("progress", task_id=task.id, progress=progress)

            converter = Converter()
            converter.convert(
                str(task.input_path),
                str(task.output_path),
                progress_callback=progress_callback
            )

            task.set_completed()
            syslog.info(f"[Worker] 任务完成: {task.input_path.name} -> {task.output_path.name}")

        except ConversionError as e:
            task.set_failed(str(e))
            raise
        except Exception as e:
            task.set_failed(f"未知错误: {str(e)}")
            raise ConversionError(str(e)) from e
        finally:
            if not task.is_final_state():
                task.set_completed()
                self._emit_event("progress", task_id=task.id, progress=1.0)

    def _task_done_callback(self, task_id: str, future: Future):
        """线程池模式：任务完成回调"""
        with self.lock:
            self.task_queue.task_completed(task_id)
            self.futures.pop(task_id, None)

        task = self.task_queue.get_task(task_id)
        if not task:
            return

        try:
            future.result()
        except CancelledError:
            task.set_cancelled()
        except Exception:
            pass  # 状态已在 _process_task_thread 中设置

        if task.status == TaskStatus.COMPLETED:
            self._emit_event("completed", task=task)
        else:
            self._emit_event("failed", task=task, error=task.error_message or "任务已取消")

    # ---- 取消任务 ----

    def cancel_task(self, task_id: str) -> bool:
        """取消任务（主线程调用）"""
        with self.lock:
            if USE_MULTIPROCESSING:
                if task_id in self._active_processes:
                    self._terminate_process(task_id)
                    task = self.task_queue.get_task(task_id)
                    if task:
                        task.set_cancelled()
                    self.task_queue.task_completed(task_id)
                    self._active_processes.pop(task_id, None)
                    self._emit_event("failed", task=task, error="用户取消")
                    syslog.info(f"[Worker] 取消运行中任务: {task_id[:8]}...")
                    return True
            else:
                if task_id in self.futures:
                    future = self.futures[task_id]
                    if not future.done():
                        future.cancel()
                        return True

            if self.task_queue.cancel_task(task_id):
                return True
            return False

    # ---- 查询 ----

    def get_active_task_count(self) -> int:
        """获取活动任务数量"""
        with self.lock:
            if USE_MULTIPROCESSING:
                return len(self._active_processes)
            return len(self.futures)

    def shutdown(self):
        """关闭工作管理器"""
        self.stop()
        if not USE_MULTIPROCESSING:
            self.executor.shutdown(wait=False)
