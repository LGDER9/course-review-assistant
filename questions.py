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
TAG_CODE = "代码"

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


WEAK_SUBJECTS = {"主讲", "课程介绍", "目录", "大纲", "本章", "总结", "前言",
                 "概述", "补充", "练习", "习题", "试一试"}


def _strip_leading(text):
    """去掉 PPT 带出来的编号和项目符号：1.2.1 / 1． / （1） / 第1章。"""
    head = re.sub(r"^[#＃•·\-—*]+\s*", "", (text or "").strip())
    head = re.sub(r"^第[一二三四五六七八九十百\d]+[章节讲部分]\s*", "", head)
    head = re.sub(r"^[（(]\s*\d+\s*[）)]\s*", "", head)
    numbered = re.match(r"^\d+(?:[.．]\d+)*(?:[.．、）)]|\s)\s*", head)
    if numbered:
        rest = head[numbered.end():]
        # 「3 + 4j」这种以数字开头的式子不能被当成编号剥掉
        if rest and rest[0] not in "+-*/=×÷":
            head = rest
    head = re.sub(r"^(例如|例|比如|试一试|练习|习题|例题)[:：]?\s*", "", head)
    return head.strip()


def _title(text, limit=20):
    """取一个像标题的短句；找不到自然边界就返回空，宁可问得笼统也别切半句。"""
    line = (text or "").strip().splitlines()[0] if text else ""
    line = _strip_leading(line)
    line = re.split(r"[。！？；;]", line)[0].strip()
    for sep in ("：", ":"):
        index = line.find(sep)
        if 2 <= index <= 18:
            line = line[:index].strip()
            break
    if len(line) > limit:
        cut = -1
        for sep in ("，", ",", "、", " "):
            index = line.find(sep, 8)
            if 8 <= index <= limit:
                cut = index
                break
        if cut < 0:
            return ""
        line = line[:cut]
    return _clean_subject(line)


def _cut_before(text, words):
    """返回最早出现的分界词之前的部分；英文单词不切半。"""
    positions = [text.find(word) for word in words if text.find(word) > 0]
    if not positions:
        return None
    index = min(positions)
    while 0 < index < len(text) and text[index - 1].isascii() and text[index - 1].isalnum():
        index -= 1
    return text[:index]


def _looks_like_code(text):
    """代码段和 >>> 交互记录不该被当成一句中文陈述去切主语。"""
    body = (text or "").strip()
    if not body:
        return False
    if body.startswith(">>>") or "print(" in body or ">>>" in body:
        return True
    if re.search(r"\b(def|class|import|return|for|while)\s+", body):
        return True
    visible = [ch for ch in body if not ch.isspace()]
    if visible:
        ascii_ratio = sum(1 for ch in visible if ch.isascii()) / len(visible)
        if ascii_ratio >= 0.6 and re.search(r"[=(){}\[\]]", body):
            return True
    return False


def _good_subject(subject, limit=20):
    """挡住「Python 原生支持复数在电脑上查」这类半句陈述。"""
    if not subject or len(subject) > limit:
        return False
    if re.search(r"[，,。；;：:]", subject):
        return False
    if subject.endswith(("在", "把", "将", "为", "是", "的", "和", "与", "及")):
        return False
    if re.search(r"在[^，。；]{0,10}(上|中|里|时|后|前)", subject):
        return False
    return True


def _clean_subject(raw):
    head = (raw or "").strip(" 　，、。：:；;“”\"'（）()#＃")
    head = _strip_leading(head)
    # 括号只开没关：多半是「命名规范（PEP 8」这种被截断的，切在括号前
    for left, right in (("（", "）"), ("(", ")")):
        if head.count(left) > head.count(right):
            head = head[: head.rfind(left)].strip()
    # 「元组和列表有几点重要的区别」→ 去掉「有几点重要」
    head = re.sub(r"有[一二三四五六七八九十两几\d]+(点|个|种|项)?(重要|主要)?的?$", "", head)
    changed = True
    while changed:
        changed = False
        for word in TAIL_WORDS:
            if head.endswith(word) and len(head) > len(word) + 1:
                head = head[: -len(word)].strip(" 　，、")
                changed = True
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

    # 0 代码段：问「这段代码在做什么」，别从 print( 中间切出半截主语
    if _looks_like_code(text):
        return _card("这段代码", "在做什么？", TAG_CODE)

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

    # 3 定义句：先认「A 称为 B」，术语是 B 而不是前面那串修饰语
    renamed = re.match(r"^.{1,40}?(称为|又称|简称)([^，。；：:]{2,16})", first)
    if renamed:
        subject = _clean_subject(renamed.group(2))
        if _good_subject(subject, 18):
            return _card(subject, "是什么？", TAG_DEF)

    # 4 定义句：X 是 / 指 / 即（「指针」里的「指」不算，「即使」不算）
    definition = re.match(r"^(.{1,24}?)(是指|指的是|是|指(?!针))", first)
    if definition:
        subject = _clean_subject(definition.group(1))
        # 主语里带逗号或括号，说明切到的是句子后半截，不是术语，别硬当定义题
        if _good_subject(subject, 20) and not subject.endswith(CLAUSE_HINTS):
            return _card(subject, "是什么？", TAG_DEF)

    appositive = re.match(r"^([^，,。；：:]{2,20})即(?!使)([^，,。；：:]{2,20})", first)
    if appositive:
        subject = _clean_subject(appositive.group(1))
        if _good_subject(subject, 20):
            return _card(subject, "是什么？", TAG_DEF)

    # 5 冒号后给解释：「用数组实现队列时会出现假溢出：……」
    colon = min([i for i in (first.find("："), first.find(":")) if i > 0], default=-1)
    if colon > 0:
        subject = _clean_subject(first[:colon])
        if subject not in WEAK_SUBJECTS and _good_subject(subject, 20):
            tail = "是怎么回事？" if any(w in subject for w in CLAUSE_HINTS) else "是什么？"
            return _card(subject, tail, TAG_DEF)

    # 6 讲实现方式：「X 通过 / 采用 / 利用……」
    how = re.match(r"^(.{1,16}?)(通过|利用|采用|借助)", first)
    if how:
        subject = _clean_subject(how.group(1))
        if subject:
            return _card(subject, "是怎么实现的？", TAG_STEP)

    # 7 用途（排在复杂度前面：「Dijkstra 算法用于求最短路径」是用途题）
    if re.search(r"(应用|用于|用途|用来)", first):
        return _card(_subject(first), "用来做什么？", TAG_USE)

    # 8 复杂度 / 查找长度
    if re.search(r"(时间复杂度|空间复杂度)", text):
        subject = _subject(first)
        if "稳定性" in head:
            return _card(subject, "的时间复杂度和稳定性如何？", TAG_COMPLEX)
        if "查找长度" in first and "时间复杂度" not in first:
            return _card(subject, "的平均查找长度是多少？", TAG_COMPLEX)
        return _card(subject, "的时间复杂度是多少？", TAG_COMPLEX)

    # 9 特点 / 性质
    if re.search(r"(特点|性质|特征|特性)", head):
        return _card(_subject(first), "有哪些特点？", TAG_FEATURE)

    # 10 做法 / 步骤
    if re.search(r"(步骤|过程|方法|思想|构造)", head):
        return _card(_subject(first), "是怎么做的？", TAG_STEP)

    # 11 兜底：认不出结构就用标题问，别把前 14 个字硬切出来当主语
    title = _title(first)
    if title and title not in WEAK_SUBJECTS and _good_subject(title, 22):
        return _card(f"「{title}」这段", "在说什么？", TAG_MISC)
    return _card("这段内容", "在说什么？", TAG_MISC)


def question_of(content):
    """卡片正面那句话。"""
    return analyze(content)["question"]


def tag_of(content):
    return analyze(content)["tag"]


def topic_of(content):
    """短名词，用在「已加入队列」这类提示语里。"""
    return analyze(content)["subject"]