import os
from pathlib import Path
from typing import Optional


def normalize_path(path: str) -> str:
    """
    标准化路径（解决中文和特殊字符问题）

    Args:
        path: 原始路径

    Returns:
        标准化后的路径
    """
    try:
        # 使用 pathlib 解析路径
        resolved = Path(path).resolve()
        return str(resolved)
    except Exception:
        # 如果 pathlib 解析失败，尝试使用 os.path
        return os.path.abspath(path)


def is_valid_path(path: str) -> bool:
    """
    检查路径是否有效

    Args:
        path: 路径

    Returns:
        是否有效
    """
    try:
        Path(path)
        return True
    except Exception:
        return False


def ensure_directory(path: str) -> bool:
    """
    确保目录存在（如果不存在则创建）

    Args:
        path: 目录路径

    Returns:
        是否成功
    """
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        return True
    except Exception:
        return False


def get_relative_path(path: str, base: str) -> Optional[str]:
    """
    获取相对路径

    Args:
        path: 目标路径
        base: 基础路径

    Returns:
        相对路径（如无法计算则返回None）
    """
    try:
        path_obj = Path(path).resolve()
        base_obj = Path(base).resolve()

        # 检查是否在同一驱动器上（Windows）
        if os.name == "nt":
            if path_obj.drive != base_obj.drive:
                return None

        return str(path_obj.relative_to(base_obj))
    except Exception:
        return None


def get_common_parent(paths: list) -> Optional[str]:
    """
    获取多个路径的公共父目录

    Args:
        paths: 路径列表

    Returns:
        公共父目录（如无公共父目录则返回None）
    """
    if not paths:
        return None

    try:
        path_objs = [Path(p).resolve() for p in paths]
        common_parts = None

        for path_obj in path_objs:
            parts = list(path_obj.parents)
            if common_parts is None:
                common_parts = set(parts)
            else:
                common_parts.intersection_update(parts)

        if common_parts:
            # 获取最深的公共目录
            deepest_common = max(common_parts, key=lambda p: len(p.parts))
            return str(deepest_common)
        else:
            return None
    except Exception:
        return None


def sanitize_filename(filename: str) -> str:
    """
    清理文件名（移除非法字符）

    Args:
        filename: 原始文件名

    Returns:
        清理后的文件名
    """
    # Windows 文件名非法字符
    illegal_chars = '<>:"/\\|?*'
    for char in illegal_chars:
        filename = filename.replace(char, '_')

    # 移除控制字符
    filename = ''.join(char for char in filename if ord(char) >= 32)

    # 限制长度（保留扩展名）
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:255 - len(ext)] + ext

    return filename


def get_home_directory() -> str:
    """
    获取用户主目录

    Returns:
        主目录路径
    """
    return str(Path.home())


def get_desktop_directory() -> str:
    """
    获取桌面目录

    Returns:
        桌面目录路径
    """
    desktop = Path.home() / "Desktop"
    if desktop.exists():
        return str(desktop)
    else:
        # 回退到主目录
        return get_home_directory()