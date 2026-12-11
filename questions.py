# -*- coding: utf-8 -*-
"""
questions.py —— 把一条知识点改写成「一个能回答的问题」

复习卡片正面以前只放一个主题词（「顺序表」「栈」），盯着它不知道该回忆什么：
是定义、特点，还是复杂度？于是整块看起来像在朗读课本。

这里按知识点的**句式结构**判类型，再套对应问法，纯规则、不联网：

    顺序表是用一段地址连续的存储单元……  →  顺序表是什么？            （定义）
    二叉树的遍历有四种：先序……          →  二叉树的遍历有哪几种？      （列举，且不透露数量）
    Dijkstra 算法用于求单源最短路径……   →  Dijkstra 算法用来做什么？  （用途）
    冒泡、简单选择、直接插入三种排序……   →  这几种排序的时间复杂度和稳定性如何？（复杂度）

将来接了 AI，生成的问句会写进数据库的 question 列，优先用那一份；
这里的规则负责"没有 AI 时也问得像句人话"，同时当 AI 的兜底。
"""

import re

TAG_DEF = "定义"
TAG_LIST = "列举"
TAG_COMPARE = "辨析"
TAG_COMPLEX = "复杂度"
TAG_FEATURE = "特点"
TAG_STEP = "过程"
TAG_USE = "用途"
TAG_MISC = "要点"

CN_NUM = "一二三四五六七八九十两\\d"

# 术语结尾的虚词，剥掉才问得像话（「栈的典型应用有」→「栈的典型应用」）
TAIL_WORDS = (
    "是指", "指的是", "是", "指", "称为", "又称", "简称", "分为", "分成",
    "包括", "有", "为", "即", "则", "用于求", "用于", "采用", "通过", "利用",
    "都", "也", "就", "还", "中", "里", "的",
)

# 术语与解释之间的分界
CUT_WORDS = (
    "是指", "指的是", "称为", "又称", "简称", "是", "指", "：", ":", "，", ",",
    "。", "；", ";", "通过", "利用", "采用", "分为", "分成", "包括",
    "用于", "应用", "从", "针对", "把", "将",
)

# 前半句像一句陈述而不是术语时，问法要换成「是怎么回事」
CLAUSE_HINTS = ("时", "会", "需要", "应该", "如果", "当")


def _first_sentence(text):
    return re.split(r"[。？！]", text, maxsplit=1)[0].strip()


def _cut_before(text, words):
    """返回最早出现的分界词之前的部分；英文单词不切半。"""
    positions = [text.find(word) for word in words if text.find(word) > 0]
    if not positions:
        return None
    index = min(positions)
    while 0 < index < len(text) and text[index - 1].isascii() and text[index - 1].isalnum():
        index -= 1
    return text[:index]


def _clean_subject(raw):
    head = (raw or "").strip(" 　，、。：:；;“”\"'（）()")
    changed = True
    while changed:
        changed = False
        for word in TAIL_WORDS:
            if head.endswith(word) and len(head) > len(word) + 1:
                head = head[: -len(word)].strip(" 　，、")
                changed = True
    if len(head) > 22:
        point = head.rfind("、", 0, 22)
        head = head[:point] if point > 6 else head[:18]
    return head.strip(" 　，、。：:")


def _subject(text, limit=40):
    head = text[:limit]
    cut = _cut_before(head, CUT_WORDS)
    return _clean_subject(cut if cut else text[:14])


def _card(subject, tail, tag):
    subject = (subject or "").strip(" 　，、。：:")
    question = f"{subject}{tail}"
    return {"question": question, "tag": tag, "subject": subject}


def analyze(content):
    """返回 {'question': 问句, 'tag': 类型, 'subject': 术语}。"""
    text = (content or "").strip()
    if not text:
        return _card("这条知识点", "是什么？", TAG_MISC)

    first = _first_sentence(text)
    head = text[:60]

    # 0 顿号开头的并列项：「冒泡、简单选择、直接插入三种排序……」
    if re.match(r"^[^，。：]{2,12}、[^，。：]{2,12}、", first) and re.search(rf"[{CN_NUM}]+\s*种", first):
        return _card("这几种排序", "的时间复杂度和稳定性如何？", TAG_COMPLEX)

    # 1 辨析
    if re.search(r"(区别|不同点|差异)", head):
        subject = _clean_subject(_cut_before(first, ("的区别", "区别", "的不同", "不同")) or first[:16])
        return _card(subject, "有什么区别？", TAG_COMPARE)

    # 2 列举：有四种 / 分为 / 包括 /「有：」
    enum = re.search(rf"(有|分为|分成|包括)\s*[{CN_NUM}]+\s*(种|类|项|点)", first)
    if enum:
        return _card(_clean_subject(first[: enum.start()]), "有哪几种？", TAG_LIST)
    if re.search(r"(?<!划)(分为|分成)|包括", first):
        subject = _clean_subject(_cut_before(first, ("分为", "分成", "包括")) or first[:14])
        return _card(subject, "有哪几种？", TAG_LIST)
    if re.search(r"有\s*[：:]", first) or re.search(r"[：:]\s*[^：:]{0,12}、", first):
        subject = _clean_subject(_cut_before(first, ("：", ":", "有：")) or first[:14])
        return _card(subject, "有哪些？", TAG_LIST)

    # 3 冒号后给解释：「用数组实现队列时会出现假溢出：……」
    colon = min([i for i in (first.find("："), first.find(":")) if i > 0], default=-1)
    if colon > 0:
        subject = _clean_subject(first[:colon])
        if subject:
            tail = "是怎么回事？" if any(w in subject for w in CLAUSE_HINTS) else "是什么？"
            return _card(subject, tail, TAG_DEF)

    # 4 定义句：X 是 / 指 / 称为（「指针」里的「指」不算）
    definition = re.match(r"^(.{1,24}?)(是指|指的是|是|指(?!针)|称为|又称|简称)", first)
    if definition:
        subject = _clean_subject(definition.group(1))
        # 主语里带逗号，说明切到的是句子后半截，不是术语，别硬当定义题
        if subject and "，" not in subject and len(subject) <= 20 \
                and not subject.endswith(CLAUSE_HINTS):
            return _card(subject, "是什么？", TAG_DEF)

    # 5 讲实现方式：「X 通过 / 采用 / 利用……」
    how = re.match(r"^(.{1,16}?)(通过|利用|采用|借助)", first)
    if how:
        subject = _clean_subject(how.group(1))
        if subject:
            return _card(subject, "是怎么实现的？", TAG_STEP)

    # 6 用途（排在复杂度前面：「Dijkstra 算法用于求最短路径」是用途题）
    if re.search(r"(应用|用于|用途|用来)", first):
        return _card(_subject(first), "用来做什么？", TAG_USE)

    # 7 复杂度 / 查找长度
    if re.search(r"(时间复杂度|空间复杂度)", text):
        subject = _subject(first)
        if "稳定性" in head:
            return _card(subject, "的时间复杂度和稳定性如何？", TAG_COMPLEX)
        if "查找长度" in first and "时间复杂度" not in first:
            return _card(subject, "的平均查找长度是多少？", TAG_COMPLEX)
        return _card(subject, "的时间复杂度是多少？", TAG_COMPLEX)

    # 8 特点 / 性质
    if re.search(r"(特点|性质|特征|特性)", head):
        return _card(_subject(first), "有哪些特点？", TAG_FEATURE)

    # 9 做法 / 步骤
    if re.search(r"(步骤|过程|方法|思想|构造)", head):
        return _card(_subject(first), "是怎么做的？", TAG_STEP)

    # 10 兜底：认不出结构，就让人把这条复述一遍
    return _card(_subject(first) or text[:14], "——这条你能说清吗？", TAG_MISC)


def question_of(content):
    """卡片正面那句话。"""
    return analyze(content)["question"]


def tag_of(content):
    return analyze(content)["tag"]


def topic_of(content):
    """短名词，用在「已加入队列」这类提示语里。"""
    return analyze(content)["subject"]