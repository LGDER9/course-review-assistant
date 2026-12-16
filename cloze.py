# -*- coding: utf-8 -*-
"""
cloze.py —— 不用录题也能练：把知识点正文里的术语挖掉

导入课件之后、题库还空着的那几天，是这个工具最该能练的时候。
这一层直接从知识点正文里挑一个术语挖成「【　　】」，让人默写：

    顺序表是用一段地址连续的存储单元依次存放线性表的数据元素……
        ↓
    用一段地址连续的存储单元依次存放线性表的数据元素……  前面那个词是什么？

选词用 questions.topic_of()：卡片正面问「顺序表是什么？」时用的就是它，
所以挖掉的位置和问句指向的是同一个词，不会出现「主语挖了、答案却是别处」。
判分只认原文那个词：写「数组」不算补上「顺序表」，少写一点或写长一点才算过。

注意这是「回忆术语」的练习，不替代题库里的计算题和简答题。
"""

import re

import questions
from console import normalize_answer

BLANK_OPEN = "【"
BLANK_FILL = "　"
BLANK_CLOSE = "】"


def blank_for(term):
    """方框宽度跟答案字数走：两个字是「【　　】」，五个字是「【　　　　】」。"""
    return BLANK_OPEN + BLANK_FILL * max(2, len(term or "")) + BLANK_CLOSE

# 这些是问句兜底词，不是真术语，拿来挖空没意义
STOP_TERMS = {
    "这条知识点", "这几种排序", "这几种", "这些", "它", "该知识点", "本知识点",
}

# 不是术语的常见开头
BAD_START = ("的", "是", "有", "在", "把", "将", "从", "对", "和", "与", "或",
             "这", "那", "该", "本", "它", "所谓", "他们", "我们")


def _usable(term, content):
    if not term or len(term) < 2 or len(term) > 20:
        return False
    if term in STOP_TERMS or term.startswith(BAD_START):
        return False
    # 13 个字往上基本是半句话，不是术语；中文术语很少这么长
    if len(term) > 12 and not term.isascii():
        return False
    if re.fullmatch(r"[\d\W_]+", term):
        return False
    # 「顺序表和链表」「A 与 B 的区别」是被连词拼起来的两样东西，挖掉它没有唯一答案。
    # 短词不拦：「异或」「逻辑与」本身就是术语。
    if len(term) > 4 and re.search(r"[和与及或]", term):
        return False
    if term.endswith(("的区别", "的比较", "的关系", "的区别是什么")):
        return False
    return term in content


def _pick_term(content):
    """先信问句主语，认不出来再从「X 是指 / 称为」里切一个。"""
    term = questions.topic_of(content)
    if _usable(term, content):
        return term

    match = re.match(r"^(.{2,16}?)(是指|指的是|称为|叫做|简称)", content)
    if match:
        candidate = match.group(1).strip(" 　，、。：:")
        if _usable(candidate, content):
            return candidate
    return ""


_SENTENCE_END = re.compile(r"(?<=[。！？；!?;])")


def _focus_sentence(content, term, limit=180):
    """只留包含术语的那一句：一条知识点里同一词出现五六次时，全挖出来没法看。"""
    parts = [part for part in _SENTENCE_END.split(content) if part.strip()]
    index = next((i for i, part in enumerate(parts) if term in part), None)
    if index is None:
        return _shorten(content, term, limit)
    text = parts[index].strip()
    # 这一句太短（比如只有「常量：」），把下一句带上，给足上下文
    if len(text) < 12 and index + 1 < len(parts):
        text += parts[index + 1].strip()
    if len(text) > limit:
        text = _shorten(text, term, limit)
    return text


def _shorten(content, term, limit=160):
    """正文太长就裁到包含空位的那一句附近，别让人在屏幕上翻半天。"""
    if len(content) <= limit:
        return content
    index = content.find(term)
    if index < 0:
        return content[:limit] + "…"
    start = max(0, index - limit // 3)
    end = min(len(content), start + limit)
    piece = content[start:end]
    if start > 0:
        piece = "…" + piece
    if end < len(content):
        piece = piece + "…"
    return piece


def make(point):
    """
    从一条知识点做一道挖空题。做不出来（没术语）返回 None，
    调用方跳过就行，不要硬造一道「【　　】是什么」的题。
    """
    content = (point["content"] or "").strip()
    if len(content) < 12:
        return None
    term = _pick_term(content)
    if not term:
        return None

    # 只保留含术语的那一句；同一句里出现两次就都挖掉，免得后一次把答案露出来
    blank = blank_for(term)
    sentence = _focus_sentence(content, term)
    body = sentence.replace(term, blank)
    blanks = body.count(blank)
    unit = "个字符" if term.isascii() else "个字"
    if blanks == 1:
        tip = f"补上方框里的词（{len(term)} {unit}）："
    else:
        tip = f"补上方框里的词（同一个 {len(term)} {unit}，共 {blanks} 处）："
    return {
        "question": f"{tip}\n{body}",
        "answer": term,
        "content": sentence,
        "chapter": point["chapter"] if "chapter" in point.keys() else "",
        "page": point["page_no"] if "page_no" in point.keys() else None,
        "kp_id": point["id"],
        "due": False,
        "qtype": "挖空",
    }


def build(book_id, chapter=None, limit=10):
    """按章节抽一批知识点做挖空题；不足 limit 就有多少给多少。"""
    import random

    import db

    points = list(db.list_knowledge(book_id, chapter=chapter))
    today = db.today()
    # 先复习今天到期的，再拿新内容热身；到期队列按重点优先，同档里保持随机
    due = [row for row in points if not row["due_date"] or row["due_date"] <= today]
    due_ids = {row["id"] for row in due}
    fresh = [row for row in points if row["id"] not in due_ids]
    due.sort(key=lambda row: (-int(row["is_key"] or 0), row["due_date"] or "", row["id"]))
    random.shuffle(fresh)

    items = []
    for point in due + fresh:
        item = make(point)
        if item:
            item["due"] = not point["due_date"] or point["due_date"] <= today
            items.append(item)
        if len(items) >= limit:
            break
    return items


def check(user_answer, answer):
    """判一道挖空：字面一致，或落在同一组同义词里，就算对。"""
    typed = normalize_answer(user_answer)
    target = normalize_answer(answer)
    if not typed:
        return False
    if typed == target:
        return True
    # 这里不认同义词：挖空问的是「原文这个词」，写「数组」不能算补上「顺序表」。
    # 同义词表留给检索层用，那边要的是「意思相近也能搜到」，标准不一样。
    # 少写一点算过，但「时间」不能顶「时间复杂度」——只写开头两个字不算记住
    if target in typed:
        return True
    import math
    if typed in target:
        return len(typed) >= max(2, math.ceil(len(target) * 0.6))
    return False