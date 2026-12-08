# -*- coding: utf-8 -*-
"""
grading.py —— 简答题的参考判分

要解决的问题：
    现在命令行做简答题是「自己判对错」，手一滑就会高估自己。这里给一个参考分：
    把参考答案切成几条要点，看你的答案里覆盖了多少，给出「对 / 大致对 / 没答到」。
    它只看字面覆盖，不懂意思，所以界面上永远允许你改判——这比假装智能诚实。

为什么不用语义模型：
    本地跑不了、离线不可用，而且判不对还很难解释。关键词覆盖至少能指着说
    「你漏了『一端』和『线性表』这两处」，学生知道该补什么，答辩时也讲得清。
    真要做语义判分，那是 AI 接口那一档的事，见 README「AI 怎么接」。
"""

import re

import synonyms

# 这些字出现在二字组合里，说明这个组合多半是「的是」「和与」这类连接，不承载知识点
STOP_CHARS = set("的了吗呢吧啊呀是在和与及或等就都也很把被对为以于其之而则又再才还"
                 "个这那些上下如即此")

# 句末、分号、序号都能切要点
SPLIT_PATTERN = re.compile(r"[；;。\n]|[①-⑩]|[（(][0-9一二三四五六七八九十][）)]")

# 一条参考答案最多切几条要点来比，太多会让分数被细枝末节摊薄
MAX_POINTS = 6


def _clean(text):
    """去掉标点和空白，只留汉字、字母、数字，避免「，」把词切断。"""
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", (text or "").lower())


def _bigrams(text):
    """取所有「两个字都不在停用字表里」的二字组合，作为可比对的最小单位。"""
    text = _clean(text)
    grams = set()
    for index in range(len(text) - 1):
        gram = text[index:index + 2]
        if gram[0] in STOP_CHARS or gram[1] in STOP_CHARS:
            continue
        grams.add(gram)
    return grams


def _student_grams(answer):
    """
    学生答案的比对单位：本身的二字组合 + 同义词表扩出来的写法。
    「删不完就是有环」和参考答案里的「存在回路」字面几乎不重合，靠同义词表能把
    「有环 → 回路」接上，不然这类答对的答案会被判成没答到。
    """
    grams = _bigrams(answer)
    for term, _weight in synonyms.expansions(answer):
        grams |= _bigrams(term)
    return grams


def split_points(answer, max_points=MAX_POINTS):
    """把参考答案切成要点，太短的碎片丢掉（「如下」「注意」这种没有信息）。"""
    parts = []
    for piece in SPLIT_PATTERN.split(answer or ""):
        piece = (piece or "").strip(" 　，,、：:")
        if len(_clean(piece)) >= 4:
            parts.append(piece)
    if not parts:
        parts = [(answer or "").strip()] if (answer or "").strip() else []
    # 要点太多时，保留前面几条（参考答案一般把最关键的写在前面）
    return parts[:max_points]


def _trim(segment):
    """去掉片段两端的连接字，「的线性表」→「线性表」。"""
    while segment and segment[0] in STOP_CHARS:
        segment = segment[1:]
    while segment and segment[-1] in STOP_CHARS:
        segment = segment[:-1]
    return segment


def _segments(clean, mask, min_len=2):
    """
    把「哪些字被覆盖了」还原成一段段连着的词，显示起来才像人话。
    直接列二字组合会变成「顺序、序表、随机、机访」这种，读着费劲。
    """
    pieces, buffer = [], ""
    for char, flag in zip(clean, mask):
        if flag:
            buffer += char
        else:
            if len(buffer) >= min_len:
                pieces.append(_trim(buffer))
            buffer = ""
    if len(buffer) >= min_len:
        pieces.append(_trim(buffer))
    return [piece for piece in pieces if len(piece) >= min_len]


def _mask_of(clean, grams):
    """把命中的二字组合在原文里标出来，返回逐字的布尔表。"""
    mask = [False] * len(clean)
    for gram in grams:
        start = clean.find(gram)
        while start != -1:
            mask[start] = mask[start + 1] = True
            start = clean.find(gram, start + 1)
    return mask


def grade(user_answer, reference, hit_line=0.45, half_line=0.20):
    """
    给简答作答一个参考判定。

    返回 dict：
        ratio     整体覆盖度（0~1）
        verdict   对 / 大致对 / 覆盖不足
        correct   建议的对错（1/0），给「直接回车采纳」用
        points    每条要点的明细：原文、覆盖度、命中的词、漏掉的词
        leak      漏掉的关键词，去重后最多 8 个，用来提示该补什么
    """
    reference = (reference or "").strip()
    user_answer = (user_answer or "").strip()
    if not reference:
        return {"ratio": 0.0, "verdict": "没法判", "correct": 0,
                "points": [], "leak": [], "reason": "这道题没有参考答案"}

    points = split_points(reference)
    if not points:
        return {"ratio": 0.0, "verdict": "没法判", "correct": 0,
                "points": [], "leak": [], "reason": "参考答案太短，没法拆要点"}

    answer_grams = _student_grams(user_answer)
    detail = []
    ratios = []
    leak = []
    for item in points:
        clean = _clean(item)
        grams = _bigrams(item)
        if not grams:
            ratios.append(1.0 if clean in _clean(user_answer) else 0.0)
            continue
        hits = grams & answer_grams
        ratio = len(hits) / len(grams)
        ratios.append(ratio)
        mask = _mask_of(clean, hits)
        got = sorted(_segments(clean, mask), key=len, reverse=True)[:3]
        lost = sorted(_segments(clean, [not flag for flag in mask]), key=len, reverse=True)[:4]
        leak.extend(lost)
        detail.append({
            "text": item,
            "ratio": ratio,
            "hits": got,
            "miss": lost,
        })

    ratio = sum(ratios) / len(ratios)

    if ratio >= hit_line:
        verdict, correct = "对", 1
    elif ratio >= half_line:
        verdict, correct = "大致对", 1
    else:
        # 不写「错」，因为答得短但意思对也会低覆盖，写「覆盖不足」更符合它实际知道的事
        verdict, correct = "覆盖不足", 0

    # 漏词去重保序，最多给 8 个，太多反而看不清
    seen = []
    for gram in leak:
        if gram not in seen:
            seen.append(gram)
    return {
        "ratio": ratio,
        "verdict": verdict,
        "correct": correct,
        "points": detail,
        "leak": seen[:8],
    }


def _short(text, limit=8):
    """漏掉的片段有时很长，显示时截一下，不然一行放不下。"""
    return text if len(text) <= limit else text[:limit] + "…"


def describe(result, width=60):
    """把判分结果写成几行人话，命令行和图形界面共用。"""
    if result.get("reason"):
        return result["reason"]
    lines = [f"参考判分：覆盖度 {result['ratio'] * 100:.0f}%　→ {result['verdict']}"]
    for index, item in enumerate(result["points"], start=1):
        text = item["text"]
        if len(text) > width:
            text = text[:width] + "…"
        mark = "✓" if item["ratio"] >= 0.5 else "✗"
        lines.append(f"  {mark} 要点{index}：{text}")
        if item["hits"]:
            lines.append(f"      命中：{'、'.join(_short(word) for word in item['hits'][:3])}")
        if item["miss"]:
            lines.append(f"      漏掉：{'、'.join(_short(word) for word in item['miss'][:4])}")
    if result["leak"]:
        lines.append(f"  没覆盖到的关键词：{'、'.join(_short(word) for word in result['leak'])}")
    return "\n".join(lines)


if __name__ == "__main__":
    demo = [
        ("栈是只允许在一端进行插入和删除的线性表",
         "栈只能在一端插入和删除，后进先出"),
        ("栈是只允许在一端进行插入和删除的线性表",
         "栈是一种线性表"),
        ("顺序表存储密度高、可随机访问，但插入删除要移动元素；链表插入删除方便，"
         "但不能随机访问，还要额外空间存指针",
         "顺序表能随机访问但插入删除慢，链表插入删除快但不能随机访问"),
        ("顺序表存储密度高、可随机访问，但插入删除要移动元素；链表插入删除方便，"
         "但不能随机访问，还要额外空间存指针",
         "不知道"),
    ]
    for ref, ans in demo:
        result = grade(ans, ref)
        print(f"\n参考答案：{ref}")
        print(f"你的答案：{ans}")
        print(describe(result))