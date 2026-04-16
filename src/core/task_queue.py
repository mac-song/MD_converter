import queue
import threading
from typing import Dict, List, Optional, Set
from .task import Task, TaskStatus
from ..utils.logger import syslog


class TaskQueue:
    """线程安全的任务队列"""

    def __init__(self, max_concurrent: int = 3):
        self.tasks: Dict[str, Task] = {}
        self.pending_queue = queue.Queue()
        self.running_tasks: Set[str] = set()
        self.enabled_tasks: Set[str] = set()
        self.max_concurrent = max_concurrent
        self.lock = threading.RLock()

    def add_task(self, task: Task) -> None:
        """添加任务到队列"""
        with self.lock:
            self.tasks[task.id] = task
            self.pending_queue.put(task.id)
            self.enabled_tasks.add(task.id)
            syslog.debug(f"[Queue] 添加任务: {task.input_path.name} (id={task.id[:8]}...), 总数={len(self.tasks)}, pending={self.pending_queue.qsize()}")

    def add_tasks(self, tasks: List[Task]) -> None:
        """批量添加任务"""
        for task in tasks:
            self.add_task(task)

    def get_next_task(self) -> Optional[Task]:
        """获取下一个待处理任务"""
        with self.lock:
            if len(self.running_tasks) >= self.max_concurrent:
                return None

            skipped = set()
            while True:
                try:
                    task_id = self.pending_queue.get_nowait()
                except queue.Empty:
                    return None

                task = self.tasks.get(task_id)
                if not task:
                    self.pending_queue.task_done()
                    continue

                if task.status == TaskStatus.PENDING and task_id in self.enabled_tasks:
                    syslog.debug(f"[Queue] 出队任务: {task.input_path.name} (id={task.id[:8]}...) running={len(self.running_tasks)}")
                    return task
                else:
                    if task.status == TaskStatus.PENDING and task_id not in self.enabled_tasks:
                        if task_id in skipped:
                            self.pending_queue.put(task_id)
                            return None
                        skipped.add(task_id)
                        self.pending_queue.put(task_id)
                        continue
                    else:
                        self.pending_queue.task_done()
                        continue

    def mark_running(self, task_id: str) -> None:
        """标记任务为运行中"""
        with self.lock:
            self.running_tasks.add(task_id)

    def task_completed(self, task_id: str) -> None:
        """标记任务完成（从运行集合中移除）"""
        with self.lock:
            self.running_tasks.discard(task_id)
            self.pending_queue.task_done()
            syslog.debug(f"[Queue] task_completed: id={task_id[:8]}... running={len(self.running_tasks)}")

    def cancel_task(self, task_id: str) -> bool:
        """取消任务（仅对PENDING状态有效）"""
        with self.lock:
            task = self.tasks.get(task_id)
            if not task:
                return False

            if task.status == TaskStatus.PENDING:
                pending_ids = []
                while True:
                    try:
                        pending_ids.append(self.pending_queue.get_nowait())
                    except queue.Empty:
                        break

                pending_ids = [tid for tid in pending_ids if tid != task_id]
                for tid in pending_ids:
                    self.pending_queue.put(tid)

                self.pending_queue.task_done()
                task.set_cancelled()
                self.enabled_tasks.discard(task_id)
                syslog.info(f"[Queue] 取消等待任务: {task.input_path.name} (id={task.id[:8]}...)")
                return True
            return False

    def retry_task(self, task_id: str) -> bool:
        """重试失败任务（重置为PENDING并重新入队）"""
        with self.lock:
            task = self.tasks.get(task_id)
            if not task or task.status != TaskStatus.FAILED:
                return False
            task.reset_to_pending()
            self.pending_queue.put(task_id)
            self.enabled_tasks.add(task_id)
            syslog.info(f"[Queue] 重试任务: {task.input_path.name} (id={task.id[:8]}...)")
            return True

    def enable_task(self, task_id: str) -> bool:
        """启用任务"""
        with self.lock:
            if task_id not in self.tasks:
                return False
            self.enabled_tasks.add(task_id)
            return True

    def disable_task(self, task_id: str) -> bool:
        """禁用任务"""
        with self.lock:
            if task_id not in self.tasks:
                return False
            self.enabled_tasks.discard(task_id)
            return True

    def enable_all_tasks(self) -> None:
        """启用所有任务"""
        with self.lock:
            self.enabled_tasks = set(self.tasks.keys())

    def disable_all_tasks_except(self, task_ids: List[str]) -> None:
        """禁用除指定任务之外的所有任务"""
        with self.lock:
            self.enabled_tasks = set(task_ids) & set(self.tasks.keys())

    def remove_task(self, task_id: str) -> bool:
        """从队列中移除任务（仅对最终状态的任务有效）"""
        with self.lock:
            task = self.tasks.get(task_id)
            if not task:
                return False
            if task.is_final_state():
                del self.tasks[task_id]
                self.enabled_tasks.discard(task_id)
                return True
            return False

    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务"""
        with self.lock:
            return self.tasks.get(task_id)

    def get_all_tasks(self) -> List[Task]:
        """获取所有任务"""
        with self.lock:
            return list(self.tasks.values())

    def get_tasks_by_status(self, status: TaskStatus) -> List[Task]:
        """按状态筛选任务"""
        with self.lock:
            return [t for t in self.tasks.values() if t.status == status]

    def get_pending_count(self) -> int:
        """获取等待任务数量"""
        with self.lock:
            return self.pending_queue.qsize()

    def get_running_count(self) -> int:
        """获取运行中任务数量"""
        with self.lock:
            return len(self.running_tasks)

    def get_completed_count(self) -> int:
        """获取已完成任务数量"""
        with self.lock:
            return sum(1 for task in self.tasks.values()
                       if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED))

    def clear_completed(self) -> int:
        """清除所有已完成的任务"""
        with self.lock:
            to_remove = [task_id for task_id, task in self.tasks.items()
                         if task.is_final_state()]
            for task_id in to_remove:
                del self.tasks[task_id]
                self.enabled_tasks.discard(task_id)
            return len(to_remove)

    def is_empty(self) -> bool:
        """队列是否为空"""
        with self.lock:
            return len(self.tasks) == 0

    def has_duplicate(self, input_path: str) -> bool:
        """检查是否已有相同输入路径的任务"""
        with self.lock:
            from pathlib import Path
            resolved = str(Path(input_path).resolve())
            return any(str(t.input_path) == resolved for t in self.tasks.values())

    def __len__(self) -> int:
        with self.lock:
            return len(self.tasks)
