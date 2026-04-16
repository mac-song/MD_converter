"""
配置持久化管理器 — 基于 configparser 读写 config.ini
"""

import configparser
import os
from pathlib import Path
from typing import Any, Optional


# 默认配置
DEFAULTS = {
    "General": {
        "output_dir": "",
        "recursive_scan": "true",
    },
    "Conversion": {
        "max_parallel": "3",
        "file_exists_policy": "覆盖",
        "per_task_timeout": "300",
        "file_size_limit_mb": "0",
    },
    "Log": {
        "debug_log_enabled": "false",
    },
    "Advanced": {
        "restore_tasks_on_startup": "false",
        "memory_threshold_mb": "0",
    },
}


class ConfigManager:
    """配置管理器（单例）"""

    _instance = None

    def __new__(cls, config_path: Optional[str] = None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, config_path: Optional[str] = None):
        if self._initialized:
            return
        self._initialized = True

        if config_path:
            self._config_path = Path(config_path)
        else:
            self._config_path = Path(__file__).parent.parent.parent / "config.ini"

        self._parser = configparser.ConfigParser()
        self._load()

    def _load(self):
        """加载配置文件，不存在则创建默认"""
        # 先写入默认值
        self._parser.read_dict(DEFAULTS)

        # 尝试读取已有配置
        if self._config_path.exists():
            try:
                self._parser.read(str(self._config_path), encoding="utf-8")
            except configparser.Error:
                # 配置文件损坏，保留默认值
                pass

        # 确保文件存在
        self.save()

    def save(self):
        """保存配置到文件"""
        try:
            self._config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as f:
                self._parser.write(f)
        except OSError:
            pass

    def get(self, section: str, key: str, fallback: Any = None) -> str:
        """获取字符串配置值"""
        return self._parser.get(section, key, fallback=fallback)

    def getint(self, section: str, key: str, fallback: int = 0) -> int:
        """获取整数配置值"""
        try:
            return self._parser.getint(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError, ValueError):
            return fallback

    def getboolean(self, section: str, key: str, fallback: bool = False) -> bool:
        """获取布尔配置值"""
        try:
            return self._parser.getboolean(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError, ValueError):
            return fallback

    def set(self, section: str, key: str, value: Any):
        """设置配置值"""
        if not self._parser.has_section(section):
            self._parser.add_section(section)
        self._parser.set(section, key, str(value))

    def reset_defaults(self):
        """恢复默认配置"""
        self._parser.read_dict(DEFAULTS)
        self.save()

    # ---- 便捷属性 ----

    @property
    def output_dir(self) -> str:
        return self.get("General", "output_dir", "")

    @output_dir.setter
    def output_dir(self, value: str):
        self.set("General", "output_dir", value)

    @property
    def recursive_scan(self) -> bool:
        return self.getboolean("General", "recursive_scan", True)

    @recursive_scan.setter
    def recursive_scan(self, value: bool):
        self.set("General", "recursive_scan", str(value).lower())

    @property
    def max_parallel(self) -> int:
        return self.getint("Conversion", "max_parallel", 3)

    @max_parallel.setter
    def max_parallel(self, value: int):
        self.set("Conversion", "max_parallel", str(max(1, min(10, value))))

    @property
    def file_exists_policy(self) -> str:
        return self.get("Conversion", "file_exists_policy", "覆盖")

    @file_exists_policy.setter
    def file_exists_policy(self, value: str):
        self.set("Conversion", "file_exists_policy", value)

    @property
    def per_task_timeout(self) -> int:
        return self.getint("Conversion", "per_task_timeout", 300)

    @per_task_timeout.setter
    def per_task_timeout(self, value: int):
        self.set("Conversion", "per_task_timeout", str(value))

    @property
    def file_size_limit_mb(self) -> int:
        return self.getint("Conversion", "file_size_limit_mb", 0)

    @property
    def debug_log_enabled(self) -> bool:
        return self.getboolean("Log", "debug_log_enabled", False)

    @debug_log_enabled.setter
    def debug_log_enabled(self, value: bool):
        self.set("Log", "debug_log_enabled", str(value).lower())

    @property
    def restore_tasks_on_startup(self) -> bool:
        return self.getboolean("Advanced", "restore_tasks_on_startup", False)
