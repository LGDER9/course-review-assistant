# -*- coding: utf-8 -*-
"""
cloze.py —— 不用录题也能练：把知识点正文里的术语挖掉

导入课件之后、题库还空着的那几天，是这个工具最该能练的时候。
这一层直接从知识点正文里挑一个术语挖成「____」，让人默写：

    顺序表是用一段地址连续的存储单元依次存放线性表的数据元素……
        ↓
    用一段地址连续的存储单元依次存放线性表的数据元素……  前面那个词是什么？

选词用 questions.topic_of()：卡片正面问「顺序表是什么？」时用的就是它，
所以挖掉的位置和问句指向的是同一个词，不会出现「主语挖了、答案却是别处」。
判分只做字面比较，但同义词表里认可的说法（下标 / 索引）也算过。

注意这是「回忆术语」的练习，不替代题库里的计算题和简答题。
"""

import re

import questions
import synonyms
from console import normalize_answer

BLANK = "____"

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
    调用方跳过就行，不要硬造一道「____是什么」的题。
    """
    content = (point["content"] or "").strip()
    if len(content) < 12:
        return None
    term = _pick_term(content)
    if not term:
        return None

    index = content.find(term)
    body = content[:index] + BLANK + content[index + len(term):]
    body = _shorten(body, BLANK)
    return {
        "question": f"补上横线处的词：\n{body}",
        "answer": term,
        "chapter": point["chapter"] if "chapter" in point.keys() else "",
        "page": point["page_no"] if "page_no" in point.keys() else None,
        "kp_id": point["id"],
        "qtype": "挖空",
    }


def build(book_id, chapter=None, limit=10):
    """按章节抽一批知识点做挖空题；不足 limit 就有多少给多少。"""
    import random

    import db

    points = list(db.list_knowledge(book_id, chapter=chapter))
    random.shuffle(points)                   # 每次打开都从不同句子开始，别老是同三条
    if chapter is None:
        # 不指定章节时优先取还没排进复习队列的，避免和「今日复习」重复
        due_ids = {row["id"] for row in db.due_points(book_id, limit=999)}
        fresh = [row for row in points if row["id"] not in due_ids]
        points = fresh + [row for row in points if row["id"] in due_ids]

    items = []
    for point in points:
        item = make(point)
        if item:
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
    # expansions 返回 [(词, 权重), …]，权重用不上
    if typed in {normalize_answer(word) for word, _weight in synonyms.expansions(answer)}:
        return True
    # 「顺序表」「线性表的顺序存储」这类多写几个字的，允许包含关系但不反向
    return len(typed) >= 2 and (typed in target or target in typed) and min(len(typed), len(target)) >= 2