import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path
from typing import Optional, Callable

from ..utils.logger import syslog

# markitdown 内部会加载 pydub（音频处理库），pydub 在模块级检查 ffmpeg
# 时会触发 RuntimeWarning。本工具只做文档转换，不涉及音频，因此过滤此警告。
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="Couldn't find ffmpeg or avconv")
    try:
        from markitdown import MarkItDown
        MARKITDOWN_AVAILABLE = True
    except ImportError:
        MARKITDOWN_AVAILABLE = False


class ConversionError(Exception):
    """转换错误异常"""
    pass


# 线程局部存储：每个线程拥有独立的 MarkItDown 实例
# MarkItDown 内部的 requests.Session 和 pdfminer 都不是线程安全的，
# 并发调用同一实例会导致连接池损坏、pdfminer 全局状态竞争，进而卡死或崩溃。
_local = threading.local()


def _get_markitdown() -> "MarkItDown":
    """获取当前线程的 MarkItDown 实例（懒初始化，每个线程仅创建一次）"""
    instance = getattr(_local, "markitdown", None)
    if instance is None:
        instance = MarkItDown()
        _local.markitdown = instance
    return instance


class Converter:
    """文件转换器，封装 markitdown 调用"""

    def __init__(self, use_cli: bool = False):
        """
        初始化转换器

        Args:
            use_cli: 是否使用命令行模式（如果Python模块不可用）
        """
        self.use_cli = use_cli or not MARKITDOWN_AVAILABLE

    def convert(self, input_path: str, output_path: str,
                progress_callback: Optional[Callable[[float], None]] = None) -> None:
        """
        转换文件

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            progress_callback: 进度回调函数，参数为0.0-1.0的进度

        Raises:
            ConversionError: 转换失败时抛出
        """
        input_path = Path(input_path).resolve()
        output_path = Path(output_path).resolve()

        if not input_path.exists():
            raise ConversionError(f"输入文件不存在: {input_path}")

        mode = "CLI" if self.use_cli else "Module"
        syslog.info(f"[转换开始] {input_path.name} -> {output_path.name} (模式={mode})")
        t0 = time.time()

        if progress_callback:
            progress_callback(0.1)

        try:
            if self.use_cli:
                self._convert_via_cli(input_path, output_path, progress_callback)
            else:
                self._convert_via_module(input_path, output_path, progress_callback)

            elapsed = time.time() - t0
            syslog.info(f"[转换完成] {input_path.name} 耗时={elapsed:.2f}s")

            if progress_callback:
                progress_callback(1.0)

        except Exception as e:
            elapsed = time.time() - t0
            syslog.error(f"[转换异常] {input_path.name} 耗时={elapsed:.2f}s 错误={e}")
            raise ConversionError(f"转换失败: {str(e)}")

    def _convert_via_cli(self, input_path: Path, output_path: Path,
                         progress_callback: Optional[Callable[[float], None]]) -> None:
        """通过命令行调用 markitdown"""
        try:
            # 构建命令
            cmd = [sys.executable, "-m", "markitdown", str(input_path), "-o", str(output_path)]
            syslog.debug(f"[CLI] 执行命令: {' '.join(cmd)}")

            if progress_callback:
                progress_callback(0.3)

            # 执行命令
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=300  # 5分钟超时
            )

            if progress_callback:
                progress_callback(0.8)

            if result.returncode != 0:
                error_msg = result.stderr or "未知错误"
                syslog.error(f"[CLI] 返回码={result.returncode} stderr={error_msg[:200]}")
                raise ConversionError(f"命令行转换失败: {error_msg}")

            # 验证输出文件
            if not output_path.exists():
                raise ConversionError("输出文件未生成")

            syslog.debug(f"[CLI] 输出文件大小={output_path.stat().st_size} bytes")

        except subprocess.CalledProcessError as e:
            raise ConversionError(f"子进程错误: {str(e)}")
        except subprocess.TimeoutExpired:
            syslog.error(f"[CLI] 转换超时: {input_path.name}")
            raise ConversionError("转换超时（5分钟），可能文件过大或进程挂起")
        except FileNotFoundError:
            raise ConversionError("markitdown 模块未找到，请确保已安装")

    def _convert_via_module(self, input_path: Path, output_path: Path,
                            progress_callback: Optional[Callable[[float], None]]) -> None:
        """通过Python模块调用 markitdown（带5分钟超时保护）"""
        from concurrent.futures import ThreadPoolExecutor as SoloExecutor, TimeoutError as FuturesTimeoutError

        if progress_callback:
            progress_callback(0.3)

        def _do_convert():
            """在子线程中执行实际转换"""
            converter = _get_markitdown()
            return converter.convert(str(input_path))

        try:
            # 用独立线程池包装转换调用，实现超时保护
            # markitdown/pdfminer 不可中断，超时后线程仍在但结果被忽略，
            # 至少不会卡死整个应用。
            with SoloExecutor(max_workers=1) as solo:
                future = solo.submit(_do_convert)
                try:
                    result = future.result(timeout=300)  # 5分钟超时
                except FuturesTimeoutError:
                    raise ConversionError("转换超时（5分钟），文件可能过大或格式异常")

            if progress_callback:
                progress_callback(0.8)

            syslog.debug(f"[Module] markitdown.convert() 返回类型={type(result).__name__}")

            if result is None:
                raise ConversionError("markitdown 转换返回了 None")

            # 检查结果对象
            if not hasattr(result, 'text_content'):
                if hasattr(result, 'content'):
                    content = result.content
                elif hasattr(result, 'text'):
                    content = result.text
                elif hasattr(result, 'markdown'):
                    content = result.markdown
                else:
                    attrs = [a for a in dir(result) if not a.startswith('_')]
                    syslog.error(f"[Module] 结果对象无可用文本属性, attrs={attrs}")
                    raise ConversionError(f"转换结果对象没有可用的文本属性: {dir(result)}")
            else:
                content = result.text_content

            # 确保内容是字符串
            if not isinstance(content, str):
                content = str(content)

            # 写入输出文件
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(content)

            syslog.debug(f"[Module] 写入完成: {output_path.name} 大小={len(content)} chars")

        except ConversionError:
            raise
        except Exception as e:
            raise ConversionError(f"模块转换失败: {str(e)}")

    def supports_format(self, file_path: str) -> bool:
        """检查是否支持该文件格式"""
        from .supported_formats import is_supported_extension
        return is_supported_extension(Path(file_path).suffix)

    @staticmethod
    def is_available() -> bool:
        """检查 markitdown 是否可用"""
        return MARKITDOWN_AVAILABLE

    @staticmethod
    def get_supported_extensions() -> list:
        """获取支持的扩展名列表"""
        from .supported_formats import SUPPORTED_EXTENSIONS
        return sorted(SUPPORTED_EXTENSIONS)
