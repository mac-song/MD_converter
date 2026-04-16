import os
from pathlib import Path
from typing import List, Set, Optional

from ..core.supported_formats import SUPPORTED_EXTENSIONS


def get_supported_files(directory: str, recursive: bool = True) -> List[Path]:
    """
    获取目录中支持的文件

    Args:
        directory: 目录路径
        recursive: 是否递归搜索子目录

    Returns:
        支持的文件路径列表
    """
    directory = Path(directory).resolve()
    if not directory.exists() or not directory.is_dir():
        return []

    if recursive:
        files = list(directory.rglob("*"))
    else:
        files = list(directory.glob("*"))

    # 过滤出支持的文件
    supported_files = []
    for file_path in files:
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            supported_files.append(file_path)

    return supported_files


def is_supported_file(file_path: str) -> bool:
    """
    检查文件是否受支持

    Args:
        file_path: 文件路径

    Returns:
        是否受支持
    """
    return Path(file_path).suffix.lower() in SUPPORTED_EXTENSIONS


def get_unique_output_path(input_path: str, output_dir: Optional[str] = None) -> Path:
    """
    获取唯一的输出文件路径（避免覆盖）

    Args:
        input_path: 输入文件路径
        output_dir: 输出目录（如为None，则输出到输入文件所在目录）

    Returns:
        输出文件路径
    """
    input_path = Path(input_path).resolve()

    if output_dir:
        output_dir = Path(output_dir).resolve()
    else:
        output_dir = input_path.parent

    output_dir.mkdir(parents=True, exist_ok=True)

    # 基础文件名
    stem = input_path.stem
    extension = ".md"
    base_path = output_dir / f"{stem}{extension}"

    # 如果文件已存在，添加数字后缀
    counter = 1
    output_path = base_path
    while output_path.exists():
        output_path = output_dir / f"{stem}_{counter}{extension}"
        counter += 1

    return output_path


def format_file_size(size_in_bytes: int) -> str:
    """
    格式化文件大小

    Args:
        size_in_bytes: 文件大小（字节）

    Returns:
        格式化后的字符串
    """
    if size_in_bytes < 1024:
        return f"{size_in_bytes} B"
    elif size_in_bytes < 1024 * 1024:
        return f"{size_in_bytes / 1024:.1f} KB"
    elif size_in_bytes < 1024 * 1024 * 1024:
        return f"{size_in_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_in_bytes / (1024 * 1024 * 1024):.1f} GB"


def get_file_info(file_path: str) -> dict:
    """
    获取文件信息

    Args:
        file_path: 文件路径

    Returns:
        文件信息字典
    """
    path = Path(file_path).resolve()
    stat = path.stat()

    return {
        "path": str(path),
        "name": path.name,
        "size": stat.st_size,
        "size_formatted": format_file_size(stat.st_size),
        "created": stat.st_ctime,
        "modified": stat.st_mtime,
        "extension": path.suffix.lower(),
    }


def safe_delete(file_path: str) -> bool:
    """
    安全删除文件

    Args:
        file_path: 文件路径

    Returns:
        是否成功删除
    """
    try:
        path = Path(file_path)
        if path.exists():
            path.unlink()
        return True
    except Exception:
        return False


def create_backup(file_path: str) -> Optional[str]:
    """
    创建文件备份

    Args:
        file_path: 文件路径

    Returns:
        备份文件路径（如创建失败则返回None）
    """
    try:
        path = Path(file_path)
        if not path.exists():
            return None

        backup_path = path.with_suffix(path.suffix + ".bak")
        counter = 1
        while backup_path.exists():
            backup_path = path.with_suffix(path.suffix + f".bak{counter}")
            counter += 1

        import shutil
        shutil.copy2(path, backup_path)
        return str(backup_path)
    except Exception:
        return None