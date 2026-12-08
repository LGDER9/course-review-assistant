# -*- coding: utf-8 -*-
"""
linker.py —— 把习题和它考的那段原文连起来

为什么需要这一步：
    做错一道题，真正该重看的不是这道题，而是课件里讲这个点的那一段。
    但录入习题时几乎没人会手动指定"这题考的是哪条知识点"，
    于是这里让程序自己找：把题干、答案、解析分别拿去检索，
    取分数最高的那几段，优先在同一个章节里找。

找到之后调用 db.push_back()，这条知识点就会被塞回明天的复习队列。
"""

import db
import search

# 检索分数低于这个值，认为"找不到真正相关的原文"，宁可不关联也不要乱关联
MIN_SCORE = 4.0


def _best_per_point(pool, texts, limit=3):
    """对一组文本分别检索，按知识点去重，同一个知识点保留最高分。"""
    best = {}
    for text in texts:
        if not text:
            continue
        for score, _coverage, kp in search.search(pool, text, top_k=limit):
            if score < MIN_SCORE:
                continue
            old = best.get(kp["id"])
            if old is None or score > old[0]:
                best[kp["id"]] = (score, kp)
    return sorted(best.values(), key=lambda item: -item[0])


def find_related(book_id, exercise, top_k=2):
    """
    找出一道题对应的知识点，返回 [(分数, 知识点记录), ...]。
    先在本章节内找，找不到再放宽到整本教材。
    """
    texts = [
        exercise["question"],
        exercise["answer"],
        exercise["explanation"] or "",
    ]

    pool = []
    chapter = exercise["chapter"] or ""
    if chapter:
        pool = db.list_knowledge(book_id, chapter)
    found = _best_per_point(pool, texts) if pool else []
    if not found:
        found = _best_per_point(db.list_knowledge(book_id), texts)
    return found[:top_k]


def push_question_back(book_id, exercise, top_k=2, days=1):
    """
    做错之后调用：找到相关知识点，打回复习队列。
    返回 [(分数, 知识点), ...]，调用方拿它来显示提示。
    """
    found = find_related(book_id, exercise, top_k=top_k)
    for _score, kp in found:
        db.push_back(kp["id"], days=days)
    return found


if __name__ == "__main__":
    # 简单的自测：拿演示数据里的题看看能关联到哪一段
    import demo_data

    db.init_db()
    demo_data.load_demo(force=True)
    book = db.get_textbook("DS-001")
    for ex in db.list_exercises(book["id"]):
        found = find_related(book["id"], ex)
        if not found:
            print(f"[未关联] {ex['question'][:30]}")
            continue
        score, kp = found[0]
        print(f"[{score:5.1f}] {ex['question'][:26]:<28} ← {kp['content'][:34]}")