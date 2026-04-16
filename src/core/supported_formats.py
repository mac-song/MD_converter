"""
支持的文件格式 — 单一真相来源

所有模块统一从这里获取支持的扩展名列表，
避免在多处硬编码导致不一致。
"""

# markitdown 支持的文件扩展名集合（小写，含点号）
# 注意：.doc（旧版Word二进制格式）markitdown 不支持，仅支持 .docx
SUPPORTED_EXTENSIONS = {
    # 文档
    ".pdf", ".docx", ".pptx", ".xlsx", ".csv",
    ".txt", ".html", ".htm", ".json", ".xml", ".epub",
    # 图片（OCR/EXIF）
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif", ".webp",
    # 音频（语音转文字）
    ".wav", ".mp3", ".m4a", ".flac", ".ogg",
}

# markitdown 不支持但用户常见的格式 — 导入时给出友好提示
UNSUPPORTED_BUT_COMMON = {
    ".doc": "旧版Word格式(.doc)不支持，请先转换为.docx",
}


def is_supported_extension(ext: str) -> bool:
    """检查扩展名是否受支持（不区分大小写）"""
    return ext.lower() in SUPPORTED_EXTENSIONS


def get_file_type_filter_string() -> str:
    """生成 Qt 文件对话框的过滤字符串"""
    all_exts = " ".join(f"*{ext}" for ext in sorted(SUPPORTED_EXTENSIONS))
    parts = [f"所有支持的文件 ({all_exts})"]
    # 按类别分组
    doc_exts = " ".join(f"*{e}" for e in sorted({".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".txt"}))
    web_exts = " ".join(f"*{e}" for e in sorted({".html", ".htm", ".json", ".xml", ".epub"}))
    img_exts = " ".join(f"*{e}" for e in sorted({".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif", ".webp"}))
    audio_exts = " ".join(f"*{e}" for e in sorted({".wav", ".mp3", ".m4a", ".flac", ".ogg"}))
    parts.append(f"文档 ({doc_exts})")
    parts.append(f"网页/数据 ({web_exts})")
    parts.append(f"图片 ({img_exts})")
    parts.append(f"音频 ({audio_exts})")
    parts.append("所有文件 (*.*)")
    return ";;".join(parts)
