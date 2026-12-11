# -*- coding: utf-8 -*-
"""
bulk_import.py —— 批量导入题库

一道一道弹窗录入，录二十道就得点八十次。这里支持把题库写成表格（Excel 另存为 CSV，
或者从 Excel 直接复制粘贴成 .txt），一次导进来。

格式（第一行必须是表头，列顺序随意）：

    章节,题型,题干,选项,答案,解析
    第1章 线性表,计算,顺序表长度 n=10 时访问第 6 个元素的地址偏移是多少,,"5*(6-1)=25",每个元素 5 字节

- 题型：选择 / 填空 / 判断 / 简答 / 论述 / 问答 / 计算，空着按简答算
- 选项：只有选择题要填，多个选项用中文分号「；」隔开
- 解析：可留空
- 逗号、制表符两种分隔都认；带 BOM 的 UTF-8 和 GBK 编码的文件都能读
"""

import csv
import io

QTYPES = ("选择", "填空", "判断", "简答", "论述", "问答", "计算")

# 表头别名：用户写「题目」也算「题干」
HEADER_ALIAS = {
    "章节": "chapter", "章": "chapter", "chapter": "chapter",
    "题型": "qtype", "类型": "qtype", "qtype": "qtype",
    "题干": "question", "题目": "question", "问题": "question", "question": "question",
    "选项": "options", "options": "options",
    "答案": "answer", "answer": "answer",
    "解析": "explanation", "说明": "explanation", "explanation": "explanation",
}

REQUIRED = ("question", "answer")

TEMPLATE = """章节,题型,题干,选项,答案,解析
第1章 线性表,计算,顺序表每个元素占 5 字节，首地址 1000，第 6 个元素的存储地址是多少,,"1000+(6-1)*5=1025",按「首地址 + (i-1)*每元素字节」算
第1章 线性表,简答,顺序表和链表各自适合什么场景,,"顺序表适合按位置随机访问；链表适合频繁插入删除",从访问方式和插入代价两方面对比
第2章 栈与队列,填空,栈的插入和删除都在______进行,,"栈顶",后进先出
"""


def template_csv():
    """给用户一份能直接照着填的模板。"""
    return TEMPLATE


def _sniff(text):
    first = text.splitlines()[0] if text.splitlines() else ""
    if "\t" in first:
        return "\t"
    return ","


def _decode(raw):
    """按 UTF-8 → GBK 的顺序试，Excel 存的 CSV 经常是 GBK。"""
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse(text):
    """
    解析成 (题目列表, 出错列表)。

    题目列表里每项是 dict：chapter / qtype / question / options / answer / explanation
    出错列表里每项是 (行号, 原因)，行号从 1 开始，和 Excel 里看到的一致。
    """
    if not text.strip():
        return [], [(0, "文件是空的")]

    rows = list(csv.reader(io.StringIO(text), delimiter=_sniff(text)))
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        return [], [(0, "没有读到任何一行")]

    header = [cell.strip() for cell in rows[0]]
    mapping = {}
    for index, name in enumerate(header):
        key = HEADER_ALIAS.get(name.lower()) or HEADER_ALIAS.get(name)
        if key and key not in mapping:
            mapping[key] = index

    missing = [name for name in REQUIRED if name not in mapping]
    if missing:
        readable = {"question": "题干", "answer": "答案"}
        names = "、".join(readable[m] for m in missing)
        return [], [(1, f"表头里找不到「{names}」，第一行需要写：章节,题型,题干,选项,答案,解析")]

    items, errors = [], []
    for offset, row in enumerate(rows[1:], start=2):
        def cell(key):
            index = mapping.get(key)
            if index is None or index >= len(row):
                return ""
            return row[index].strip()

        question = cell("question")
        answer = cell("answer")
        qtype = cell("qtype") or "简答"

        if not question and not answer:
            continue
        if not question:
            errors.append((offset, "题干是空的"))
            continue
        if not answer:
            errors.append((offset, "答案是空的"))
            continue
        if qtype not in QTYPES:
            errors.append((offset, f"题型「{qtype}」不认识，只能是 " + " / ".join(QTYPES)))
            continue
        if qtype == "选择" and not cell("options"):
            errors.append((offset, "选择题没写选项"))
            continue

        items.append({
            "chapter": cell("chapter"),
            "qtype": qtype,
            "question": question,
            "options": cell("options"),
            "answer": answer,
            "explanation": cell("explanation"),
        })

    if not items and not errors:
        errors.append((0, "表头下面没有数据行"))
    return items, errors


def parse_file(path):
    """读文件并解析，编码自动判断。"""
    with open(path, "rb") as handle:
        return parse(_decode(handle.read()))