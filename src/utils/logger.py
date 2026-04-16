import logging
import os
import threading
from datetime import datetime
from pathlib import Path


class SystemLogger:
    """系统日志管理器 — 支持运行时开关"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self._logger = logging.getLogger("markitdown_converter")
        self._logger.setLevel(logging.DEBUG)
        self._logger.addHandler(logging.NullHandler())

        self._file_handler = None
        self._enabled = False
        self._log_dir = Path(__file__).parent.parent.parent / "logs"
        self._log_dir.mkdir(parents=True, exist_ok=True)

    def enable(self) -> str:
        """
        开启文件日志

        Returns:
            日志文件路径
        """
        if self._enabled:
            return self._log_file_path

        with self._lock:
            self._log_file_path = str(
                self._log_dir / f"system_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
            )

            self._file_handler = logging.FileHandler(
                self._log_file_path, encoding="utf-8"
            )
            self._file_handler.setLevel(logging.DEBUG)
            formatter = logging.Formatter(
                "%(asctime)s.%(msecs)03d [%(threadName)-12s] %(levelname)-5s %(message)s",
                datefmt="%H:%M:%S",
            )
            self._file_handler.setFormatter(formatter)
            self._logger.addHandler(self._file_handler)
            self._logger.propagate = False
            self._enabled = True

            self._logger.info("=" * 60)
            self._logger.info("系统日志已开启")
            self._logger.info("=" * 60)

            return self._log_file_path

    def disable(self) -> None:
        """关闭文件日志"""
        if not self._enabled:
            return

        with self._lock:
            self._logger.info("=" * 60)
            self._logger.info("系统日志已关闭")
            self._logger.info("=" * 60)

            if self._file_handler:
                self._file_handler.close()
                self._logger.removeHandler(self._file_handler)
                self._file_handler = None
            self._enabled = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def log_file_path(self) -> str:
        return getattr(self, "_log_file_path", "")

    # ---- 便捷方法，调用方不需要关心 logger 实例 ----

    def debug(self, msg: str) -> None:
        if self._enabled:
            self._logger.debug(msg)

    def info(self, msg: str) -> None:
        if self._enabled:
            self._logger.info(msg)

    def warning(self, msg: str) -> None:
        if self._enabled:
            self._logger.warning(msg)

    def error(self, msg: str) -> None:
        if self._enabled:
            self._logger.error(msg)


# 全局单例
syslog = SystemLogger()
