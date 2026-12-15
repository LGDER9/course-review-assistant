# -*- coding: utf-8 -*-
"""
file_parser.py —— 读取课件并把长文本切成一条条知识点

支持的格式：
    .txt / .md        只用标准库，任何时候都能用
    .docx             只用标准库（zip + XML），老师发的 Word 讲义直接能导
    .pdf / .pptx      需要可选依赖（pypdf、python-pptx），没装会给出提示而不是报错崩溃

设计原则：基础功能不依赖第三方库，装了解析库再多两种格式。
"""

import re
from pathlib import Path

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".text"}
PDF_SUFFIXES = {".pdf"}
PPT_SUFFIXES = {".pptx"}
DOCX_SUFFIXES = {".docx"}

# 章节数字可能是阿拉伯数字，也可能是中文数字
_NUM = r"[0-9一二三四五六七八九十百零两]+"

# 各种写法的章节标题：第3章 / 第三章 / 第三讲 / 第3部分 / 专题二 / Part 3 / Chapter 3 / 3.1 / 一、/（二）
CHAPTER_PATTERNS = [
    re.compile(rf"^第\s*{_NUM}\s*(部分|单元|模块|章|节|讲|课|篇)"),
    re.compile(rf"^专题\s*{_NUM}"),
    re.compile(r"^(Part|Chapter|Unit|Module|Lecture|Section)\s*\d+", re.I),
    re.compile(r"^\d{1,2}(\.\d{1,2}){0,2}\s*[、.．)）]?\s*\S"),
    re.compile(rf"^[（(]\s*[一二三四五六七八九十]{{1,3}}\s*[）)]"),
    re.compile(rf"^[一二三四五六七八九十]{{1,3}}\s*[、.．]"),
]

# 英文标题前缀统一成中文写法，中英混排的课件章节才排得齐
EN_PREFIX = {
    "chapter": "第{}章",
    "part": "第{}部分",
    "section": "第{}节",
    "unit": "第{}单元",
    "module": "第{}模块",
    "lecture": "第{}讲",
}

_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

# 这些看起来像标题、其实是日期或页码，不能当章节
NOT_CHAPTER = [
    re.compile(r"^\s*\d{4}\s*年"),          # 2019 年 8 月 29 日
    re.compile(r"^\s*\d{1,3}\s*$"),          # 纯数字，页码
    re.compile(r"^\s*[（(]?\s*第?\s*\d+\s*[页版]\s*[）)]?\s*$"),
]


def _cn_to_int(text):
    """把「三」「十一」「二十」这类中文数字转成整数，已经是数字就直接取。"""
    text = text.strip()
    if text.isdigit():
        return int(text)
    if text.startswith("零"):
        # 「一百零二」的零只是占位，去掉再算，否则后面按两位数解析会得到 0
        return _cn_to_int(text[1:])
    if "百" in text:
        left, _, right = text.partition("百")
        hundreds = _CN_DIGITS.get(left, 1) if left else 1
        rest = _cn_to_int(right) if right else 0
        return hundreds * 100 + rest
    if "十" in text:
        left, _, right = text.partition("十")
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(text) == 1:
        return _CN_DIGITS.get(text, 0)
    return 0


def normalize_chapter(title):
    """
    把章节标题统一成一种写法，方便同一门课的多个课件排在一起：
        第三章 线性表        → 第3章 线性表
        第 3 章  线性表      → 第3章 线性表
        第三讲 树            → 第3讲 树
        Chapter 3 Trees     → 第3章 Trees
        专题二 综合应用      → 专题2 综合应用
        3.1 线性表的定义     → 3.1 线性表的定义（保持不变）
    认不出来就原样返回，不会把正文改坏。
    """
    # 去掉包在外面的方括号/圆括号，但保留「（二）栈」里表示序号的括号
    text = title.strip().strip(" 　")
    text = re.sub(r"[【\[]\s*([^】\]]+?)\s*[】\]]", r"\1", text)
    text = text.strip(" 　:：-—")
    if not text:
        return title
    # 日期原样返回，别被下面的数字规则改坏（2019 年 → 20 19 年）
    if re.match(r"^\d{4}\s*年", text):
        return title

    match = re.match(rf"^第\s*({_NUM})\s*(部分|单元|模块|章|节|讲|课|篇)", text)
    if match:
        rest = text[match.end():].strip(" 　:：-—")
        number = _cn_to_int(match.group(1))
        head = f"第{number}{match.group(2)}"
        return f"{head} {rest}".strip()

    match = re.match(rf"^专题\s*({_NUM})", text)
    if match:
        rest = text[match.end():].strip(" 　:：-—")
        return f"专题{_cn_to_int(match.group(1))} {rest}".strip()

    match = re.match(r"^(Part|Chapter|Unit|Module|Lecture|Section)\s*(\d+)", text, re.I)
    if match:
        rest = text[match.end():].strip(" 　:：-—")
        head = EN_PREFIX[match.group(1).lower()].format(int(match.group(2)))
        return f"{head} {rest}".strip()

    match = re.match(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\s*[、.．)）]?\s*(.*)$", text)
    if match and match.group(2).strip() and _numeric_heading_ok(text):
        return f"{match.group(1)} {match.group(2).strip()}"

    # 「一、绪论」「（二）栈」这种标号，只把全角标点换成半角
    text = re.sub(r"^([一二三四五六七八九十]{1,3})\s*[．.]\s*", r"\1、", text)
    text = re.sub(r"^[（(]\s*([一二三四五六七八九十]{1,3})\s*[）)]\s*", r"（\1）", text)
    return text


def chapter_key(chapter):
    """
    章节的分组键：同一章的不同写法得到同一个键，用来提示「这两章可能是同一个」。
        「第3章 树」和「第三章 树与二叉树」 → 都是 第3章
        「3.1 线性表的定义」 → 3.1（小节不合并，只合并同级）
    认不出来就用原章节名当键。
    """
    name = normalize_chapter(chapter or "")
    match = re.match(rf"^第(\d+)(部分|单元|模块|章|节|讲|课|篇)", name)
    if match:
        return f"第{match.group(1)}{match.group(2)}"
    match = re.match(r"^专题(\d+)", name)
    if match:
        return f"专题{match.group(1)}"
    match = re.match(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\b", name)
    if match:
        return match.group(1)
    return name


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


def extract_docx(path):
    """
    提取 Word（.docx）正文。返回 (文本, 提示信息)。

    .docx 本质是个 zip，正文在 word/document.xml，只用标准库就能读，
    不用额外装 python-docx。每个段落之间留空行，切分时一段就是一条候选。
    """
    import zipfile
    import xml.etree.ElementTree as ET

    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(path) as package:
            if "word/document.xml" not in package.namelist():
                return "", "这不是有效的 Word 文件（缺 word/document.xml）"
            root = ET.fromstring(package.read("word/document.xml"))
    except Exception as exc:
        return "", f"解析 Word 失败：{exc}"

    blocks = []
    for paragraph in root.iter(f"{ns}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{ns}t")).strip()
        if not text:
            continue
        blocks.append(text)   # 段落之间靠 join 的空行分隔，章节标题交给 detect_chapter

    if not blocks:
        return "", "Word 里没有提取到文字，可能是空的或者全是图片"
    # 必须用空行分隔：切分知识点是按空行分段的，只给单换行会把整篇 Word 粘成一条
    return "\n\n".join(blocks), f"成功提取 {len(blocks)} 段文字"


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
    if suffix in DOCX_SUFFIXES:
        return extract_docx(path)
    if suffix == ".ppt":
        return "", "旧版 .ppt 格式不支持，请在 PowerPoint 里另存为 .pptx"
    if suffix == ".doc":
        return "", "旧版 .doc 格式不支持，请在 Word 里另存为 .docx"
    return "", f"暂不支持的格式：{suffix}，目前支持 txt / md / pdf / pptx / docx"


# ---------------------------------------------------------------- 切分
def _merge_cjk_space(text):
    """去掉两个汉字之间的空格，中文排版不需要字间空格。"""
    return re.sub(r"(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])", "", text)


def _normalize(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 有些 PDF 的字体映射会把「第一章　总则」里的空白提成一个怪字，
    # 变成「第一章摇 总则」。章号后面紧跟一个字再跟空白的，基本就是这种错位，去掉它。
    text = re.sub(rf"(第\s*{_NUM}\s*[章节讲课篇])[\u4e00-\u9fff](?=[ \t　])", r"\1", text)
    # 把各种横向空白（普通空格、全角空格、不换行空格等）统一成一个半角空格
    text = re.sub(r"[^\S\n]+", " ", text)
    # 有些 PDF 的文字层会在每个汉字之间插入空格，例如「共 青 团 中 央」，
    # 这样检索「共青团」就匹配不到了，所以把两个汉字之间的空格去掉。
    text = _merge_cjk_space(text)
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


def _numeric_heading_ok(text):
    """
    「3. 栈是只允许在一端插入和删除的线性表」这种，是正文里带编号的一句话，不是章节。
    去掉编号后还剩一长句、或者带逗号句号的，就不认。

    阈值定在 12 个字：PPT 导出的正文经常整行没有句号，靠标点判断不住，
    只能靠长度。「3.1 线性表的定义」这类真标题去掉编号只剩几个字，够用。
    """
    rest = re.sub(r"^\d{1,2}(?:\.\d{1,2}){0,2}\s*[、.．)）]?\s*", "", text)
    if not rest:
        return True
    return len(rest) <= 12 and not re.search(r"[，。；！？]", rest)


_CHAPTER_WORDS = re.compile(r"第\s*[0-9一二三四五六七八九十百零两]+\s*[章节讲部]|专题|Chapter|Part", re.I)


def is_junk_chapter(name):
    """
    代码课件里，`3 + 4j`、`1 st_student`、`19 67208814672` 这种行会被误认成章节。
    界面上把这些明显不是章节名字的滤掉，免得下拉框里全是乱码。
    真章节（带「第X章 / 专题 / Chapter」）一律不动。
    """
    text = (name or "").strip()
    if not text:
        return False
    if _CHAPTER_WORDS.search(text):
        return False
    if re.fullmatch(r"[\d\s.,:;+\-]*", text):
        return True
    if re.search(r"[=+*/<>{}[\]\\|^%_]", text):
        return True
    if re.search(r"[A-Za-z]", text) and not re.search(r"[\u4e00-\u9fff]", text):
        return True
    # 「3 字典」这种编号 + 一两个字的，是列表项不是章
    if re.fullmatch(r"\d{1,2}\s*[\u4e00-\u9fff]{1,3}", text):
        return True
    return False


def is_section_title(line):
    """
    小节级标题：「3.1 栈的定义」「第 3 节 栈」。
    它只用来把上下两段切开，不切换所属章节——否则一门课六章会被拆成几十个「章」，
    复习重点的章节表就没法看了。课件里根本没写章标题时，才退而用它当章节。
    """
    text = line.strip().strip("　")
    if not text or len(text) > 30 or text[-1] in "。？！；，":
        return False
    if re.match(r"^\d{1,2}\.\d{1,2}", text):
        return _numeric_heading_ok(text)
    return bool(re.match(rf"^第\s*{_NUM}\s*节", text))


def _heading_ok(text):
    """
    标题不会太长，「一、决定论的真正问题：它把"谁在决定"给藏起来了」这种带冒号的长句
    其实是正文里的观点，被当成章会让章节表变成一堆碎条目。
    冒号/逗号前面超过 6 个字的，就不当标题（「第3章：线性表」这种仍认）。
    """
    for sep in ("：", ":", "，", ","):
        pos = text.find(sep)
        if pos > 6:
            return False
    # 标题里不会出现句号分号，「（一）政治思想上先进。坚持…」是在讲条款，不是章名
    if "。" in text or "；" in text or ";" in text:
        return False
    return True


def detect_chapter(line, current):
    """判断这一行是不是章节标题，是就返回归一后的章节名，否则返回原章节。"""
    stripped = line.strip().strip("　")
    if not stripped or len(stripped) > 30:
        return current
    # 以句末标点结尾的都是在说事，不是标题
    if stripped[-1] in "。？！；，":
        return current
    for pattern in NOT_CHAPTER:
        if pattern.match(stripped):
            return current
    # 「第 3 页」这类页码标记不算章节
    if re.match(r"^[（(]第\s*\d+\s*页[）)]$", stripped):
        return current
    if not _heading_ok(stripped):
        return current

    # 【第4章】图 这种带方括号的，去掉括号再试一次
    probe = re.sub(r"^[【\[]\s*", "", stripped)
    for pattern in CHAPTER_PATTERNS:
        if not (pattern.match(stripped) or pattern.match(probe)):
            continue
        if probe[0].isdigit() and not _numeric_heading_ok(probe):
            return current
        return normalize_chapter(stripped)
    return current


def _is_noise(text, chapter):
    """
    过滤掉明显不是知识点的内容：
    - 和章节标题完全一样（PPT 的页眉重复）
    - 纯英文的短标题，比如幻灯片上的英文副标题
    """
    stripped = text.strip()
    if stripped == chapter.strip():
        return True
    if not re.search(r"[\u4e00-\u9fff]", stripped):
        if len(stripped.split()) <= 10:
            return True
    return False


def split_points(text, min_len=20, max_len=500):
    """
    把整篇文字切成知识点。
    返回 [(章节, 内容, 页码), ...]，纯文本文件页码为 0。

    规则：
        1. 识别「（第 N 页）」标记，记录当前页码，不把它当成正文
        2. 识别章节标题行，后续内容都归到该章节
        3. 空行分段；段太短合并、太长再切
    """
    text = _normalize(text)
    if not text:
        return []

    points = []
    chapter = "未分章"
    page = 0
    buffer = []

    def flush():
        nonlocal buffer
        if not buffer:
            return
        block = " ".join(buffer).strip()
        buffer = []
        block = re.sub(r"（第\s*\d+\s*页）", "", block).strip()
        block = _merge_cjk_space(block)   # 多行拼接后又插回了汉字间的空格，这里再合一次
        if len(block) < min_len:
            return
        if _is_noise(block, chapter):
            return
        for chunk in _split_long(block, max_len):
            chunk = chunk.strip()
            if len(chunk) >= min_len and not _is_noise(chunk, chapter):
                points.append((chapter, chunk, page))

    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            flush()
            continue

        # 页码标记：先把上一页的内容收尾，再切换到新页码
        page_match = re.match(r"^[（(]第\s*(\d+)\s*页[）)]$", stripped)
        if page_match:
            flush()
            page = int(page_match.group(1))
            continue

        # 小节标题（3.1 / 第3节）只切成两段，不换章节；标题本身也不进正文。
        # 这一步必须放在章节识别之前，否则 3.1 会先把章名顶掉。
        if chapter != "未分章" and is_section_title(stripped):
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


# ---------------------------------------------------------------- 覆盖率检查
def page_stats(text):
    """
    按页统计 (字符数, 有效行数)，返回 {页码: (字符数, 行数)}。
    纯 txt 没有页码标记，返回空字典。
    """
    stats = {}
    page = 0
    for line in _normalize(text).split("\n"):
        stripped = line.strip()
        match = re.match(r"^[（(]第\s*(\d+)\s*页[）)]$", stripped)
        if match:
            page = int(match.group(1))
            stats.setdefault(page, (0, 0))
            continue
        if page:
            chars, lines = stats.get(page, (0, 0))
            stats[page] = (chars + len(stripped), lines + (1 if stripped else 0))
    return stats


def page_coverage(text, points, min_chars=5, short_chars=60, short_lines=3):
    """
    检查有没有"这页明明有字，却没切出任何知识点"的情况。

    返回 dict：
        pages     总页数（没有页码信息时为 0）
        blank     几乎没提取到文字的页码（图片页、扫描页，需要 OCR）
        short     有字但只有几行的页码（封面、目录、章节过渡页，属于正常）
        lost      有字而且不少、却没产出知识点的页码（这种才要人工核对）

    故意把 short 和 lost 分开：一页只写着「CHAPTER 03 / 第三节 人工智能的双刃剑」
    本来就切不出知识点，不能和"整页正文都丢了"混在一起报警，否则每次导入都在喊狼来了。
    """
    stats = page_stats(text)
    if not stats:
        return {"pages": 0, "blank": [], "short": [], "lost": []}

    produced = {item[2] for item in points if len(item) > 2 and item[2]}
    blank, short, lost = [], [], []
    for page, (chars, lines) in sorted(stats.items()):
        if chars < min_chars:
            blank.append(page)
        elif page in produced:
            continue
        elif chars < short_chars or lines <= short_lines:
            short.append(page)
        else:
            lost.append(page)
    return {"pages": len(stats), "blank": blank, "short": short, "lost": lost}


def describe_coverage(report, limit=8):
    """把覆盖率结果写成人话，给命令行和图形界面直接用。没有页码就返回空串。"""
    if not report or not report["pages"]:
        return ""

    def listing(pages):
        text = "、".join(map(str, pages[:limit]))
        return text + (" 等" if len(pages) > limit else "")

    parts = []
    if report["blank"]:
        parts.append(f"第 {listing(report['blank'])} 页几乎没提到文字"
                     "（图片页或扫描页需要先做 OCR）")
    if report["short"]:
        parts.append(f"第 {listing(report['short'])} 页内容很短，多半是封面、目录或章节过渡页")
    if report["lost"]:
        parts.append(f"第 {listing(report['lost'])} 页文字不少却没切出知识点，建议打开原文件核对")

    if not parts:
        return f"{report['pages']} 页都切出了内容，没有漏页。"
    return "；".join(parts)