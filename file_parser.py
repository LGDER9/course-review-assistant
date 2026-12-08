# -*- coding: utf-8 -*-
"""
file_parser.py —— 读取课件并把长文本切成一条条知识点

支持的格式：
    .txt / .md        只用标准库，任何时候都能用
    .pdf / .pptx      需要可选依赖（pypdf、python-pptx），没装会给出提示而不是报错崩溃

设计原则：基础功能不依赖第三方库，装了解析库再多两种格式。
"""

import re
from pathlib import Path

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".text"}
PDF_SUFFIXES = {".pdf"}
PPT_SUFFIXES = {".pptx"}

# 章节标题的常见写法：第3章 / 第三章 / 3.1 / 一、
CHAPTER_PATTERNS = [
    re.compile(r"^\s*第\s*[0-9一二三四五六七八九十百]+\s*[章节讲课]"),
    re.compile(r"^\s*\d+(\.\d+){0,2}\s*[、.．)）]?\s*\S"),
    re.compile(r"^\s*[一二三四五六七八九十]+\s*[、.．]"),
]


# ---------------------------------------------------------------- 读文件
def read_text_file(path):
    """读纯文本，先试 UTF-8，失败再试 GBK（Windows 上老师给的 txt 常见编码）。"""
    raw = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def extract_pdf(path):
    """提取 PDF 文字。返回 (文本, 提示信息)。"""
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            return "", "未安装 pypdf，无法解析 PDF。可执行：pip install pypdf"

    try:
        reader = PdfReader(str(path))
        pages = []
        for index, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if text.strip():
                pages.append(f"（第 {index} 页）\n{text}")
        if not pages:
            return "", "PDF 里没有提取到文字，可能是扫描版图片，需要先做 OCR"
        return "\n\n".join(pages), f"成功提取 {len(pages)} 页文字"
    except Exception as exc:
        return "", f"解析 PDF 失败：{exc}"


def extract_pptx(path):
    """提取 PPTX 每页的文字。返回 (文本, 提示信息)。"""
    try:
        from pptx import Presentation
    except ImportError:
        return "", "未安装 python-pptx，无法解析 PPT。可执行：pip install python-pptx"

    try:
        prs = Presentation(str(path))
        slides = []
        for index, slide in enumerate(prs.slides, start=1):
            pieces = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text = shape.text_frame.text.strip()
                    if text:
                        pieces.append(text)
                if shape.has_table:
                    for row in shape.table.rows:
                        cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                        if cells:
                            pieces.append(" | ".join(cells))
            if pieces:
                slides.append(f"（第 {index} 页）\n" + "\n".join(pieces))
        if not slides:
            return "", "PPT 里没有提取到文字，可能全是图片"
        return "\n\n".join(slides), f"成功提取 {len(slides)} 页文字"
    except Exception as exc:
        return "", f"解析 PPT 失败：{exc}"


def extract_any(path):
    """统一入口：根据后缀选解析方式，返回 (文本, 提示信息)。"""
    path = Path(path)
    if not path.exists():
        return "", f"文件不存在：{path}"
    suffix = path.suffix.lower()

    if suffix in TEXT_SUFFIXES:
        return read_text_file(path), "读取成功"
    if suffix in PDF_SUFFIXES:
        return extract_pdf(path)
    if suffix in PPT_SUFFIXES:
        return extract_pptx(path)
    if suffix == ".ppt":
        return "", "旧版 .ppt 格式不支持，请在 PowerPoint 里另存为 .pptx"
    return "", f"暂不支持的格式：{suffix}，目前支持 txt / md / pdf / pptx"


# ---------------------------------------------------------------- 切分
def _normalize(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_long(block, max_len=500):
    """一段太长就按句子切开，避免一条知识点上千字。"""
    if len(block) <= max_len:
        return [block]
    sentences = re.split(r"(?<=[。！？；])", block)
    chunks, buffer = [], ""
    for sentence in sentences:
        if not sentence:
            continue
        if len(buffer) + len(sentence) > max_len and buffer:
            chunks.append(buffer)
            buffer = sentence
        else:
            buffer += sentence
    if buffer:
        chunks.append(buffer)
    return chunks


def detect_chapter(line, current):
    """判断这一行是不是章节标题，是就返回它，否则返回原章节。"""
    stripped = line.strip()
    if not stripped or len(stripped) > 30:
        return current
    for pattern in CHAPTER_PATTERNS:
        if pattern.match(stripped) and not stripped.endswith("。"):
            return stripped
    # 「第 3 页」这类页码标记不算章节
    if re.match(r"^（第\s*\d+\s*页）$", stripped):
        return current
    return current


def split_points(text, min_len=20, max_len=500):
    """
    把整篇文字切成知识点。
    返回 [(章节, 内容), ...]

    规则：
        1. 识别章节标题行，后续内容都归到该章节
        2. 空行分段；段太短合并、太长再切
        3. 去掉「（第 N 页）」这类页码标记
    """
    text = _normalize(text)
    if not text:
        return []

    points = []
    chapter = "未分章"
    buffer = []

    def flush():
        nonlocal buffer
        if not buffer:
            return
        block = " ".join(buffer).strip()
        buffer = []
        block = re.sub(r"（第\s*\d+\s*页）", "", block).strip()
        if len(block) < min_len:
            return
        for chunk in _split_long(block, max_len):
            chunk = chunk.strip()
            if len(chunk) >= min_len:
                points.append((chapter, chunk))

    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        new_chapter = detect_chapter(stripped, chapter)
        if new_chapter != chapter:
            flush()
            chapter = new_chapter
            continue
        buffer.append(stripped)

    flush()
    return points


def parse_file_to_points(path, min_len=20):
    """读取文件并直接切成知识点，返回 (知识点列表, 提示信息)。"""
    text, message = extract_any(path)
    if not text:
        return [], message
    points = split_points(text, min_len=min_len)
    return points, f"{message}，切出 {len(points)} 条知识点"