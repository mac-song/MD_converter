#!/usr/bin/env python3
"""
MarkItDown 批量转换工具

一个图形界面工具，用于批量将各种文件格式转换为 Markdown 格式。
使用 markitdown 进行文件转换。
"""

import sys
import os

# 添加项目根目录到 Python 路径
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from src.gui.main_window_qt import main


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"程序启动失败: {e}")
        sys.exit(1)
