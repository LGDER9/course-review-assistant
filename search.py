# -*- coding: utf-8 -*-
"""
search.py —— 检索与重点提取（只用标准库，不依赖任何第三方库）

为什么自己写而不用现成搜索引擎？
    课程项目要能离线跑、老师拿到就能运行，所以这里用最朴素但有效的方法：
    1) 分词：英文数字按单词切；中文切成「二字词 + 三字词」，再叠加上原文整串匹配
    2) 打分：TF-IDF 思路 —— 某个词越稀有、在这段里出现越多，得分越高
    3) 加权：查询的整串原样出现在文段里，额外加高分（最精准的命中）
    4) 覆盖：命中了查询中越多不同的词，得分再乘一个系数

这样即使不接大模型，也能把「课件里讲这个知识点的那一段」捞出来。
"""

import math
import re
import warnings
from collections import Counter

import synonyms

# jieba 是可选依赖：装了就用真正的中文分词，没装就退回 n-gram 切分。
# 这样项目在没装任何第三方库的机器上依然能跑，不会因为缺包直接崩。
try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")      # jieba 自带一个 Python 3.13 的转义警告，屏蔽掉
        import jieba
        jieba.setLogLevel(60)                # 关掉「Building prefix dict」那行日志
    _HAS_JIEBA = True
except Exception:
    _HAS_JIEBA = False

# 分词方式，可选 ngram / jieba / hybrid。
# 默认 ngram：跑过 eval_retrieval.py 的评测，jieba 在精确查询上略降、改写查询上略升，
# 总数打平，所以不值得为此引入依赖。装了 jieba 想对比，改这一行或跑评测脚本即可。
TOKENIZER = "ngram"

# 相关性下限：分数低于最高分这个比例的结果直接丢弃。
# 目的是把「只碰上一个常见词」的凑数结果挡掉，让返回列表更干净。
MIN_RATIO = 0.15

# 是否用 synonyms.py 的同义词表扩写查询。
# 关掉就退回纯关键词匹配，评测脚本会两种都跑一遍，对比数字。
USE_SYNONYMS = True

# 中文停用词，查询和文档里都过滤掉，避免「的」「是」这类词把分数抬起来
STOPWORDS = {
    "的", "了", "是", "在", "和", "与", "及", "或", "等", "中", "对", "为", "上", "下",
    "有", "个", "这", "那", "什么", "怎么", "如何", "哪些", "多少", "一个", "可以",
    "我们", "你们", "就是", "以及", "所以", "因为", "但是", "如果", "这个", "那个",
    "进行", "能够", "需要", "使用", "具有", "一种", "不是", "没有", "时候",
}

# 出现这些词，说明这一段很可能是老师划的重点
KEY_WORDS = [
    "定义", "概念", "特点", "区别", "性质", "结论", "定理", "公式", "原理",
    "时间复杂度", "空间复杂度", "复杂度", "优点", "缺点", "适用", "条件",
    "步骤", "必须", "注意", "重点", "考点", "必考", "核心", "本质", "前提",
]

_ZH = r"[\u4e00-\u9fff]"


def _keep_token(token):
    """停用词直接丢掉。

    曾经试过把「和中」「时先」这类口语连接词也过滤掉（按首字在虚词表里判断），
    结果精确题 Recall@1 从 100% 掉到 95.8%——因为「个结」这种跨词的二字组合
    也被连坐删了。有评测才敢做减法，最后放弃了这个改动。
    """
    return bool(token) and token not in STOPWORDS


def _tokenize_jieba(text):
    """用 jieba 的搜索引擎模式切词，它会额外给出长词内部的短词，召回更全。"""
    tokens = []
    for word in jieba.cut_for_search(text.lower()):
        word = word.strip()
        if not word or not _keep_token(word):
            continue
        if re.search(_ZH, word):
            if len(word) >= 2:
                tokens.append(word)
        elif re.fullmatch(r"[a-z0-9_]{2,}", word):
            tokens.append(word)
    return tokens


def _tokenize_ngram(text):
    """没有 jieba 时的保底方案：中文切成二字词 + 三字词。"""
    text = text.lower()
    tokens = []

    # 1. 英文 / 数字 / 下划线，长度 >= 2
    tokens.extend(re.findall(r"[a-z0-9_]{2,}", text))

    # 2. 中文：按连续汉字段切二字词、三字词
    for seg in re.findall(_ZH + r"+", text):
        n = len(seg)
        if n < 2:
            continue
        for i in range(n - 1):
            tokens.append(seg[i:i + 2])
        for i in range(n - 2):
            tokens.append(seg[i:i + 3])
    return [t for t in tokens if _keep_token(t)]


def _tokenize_hybrid(text):
    """
    jieba 切出的词 + n-gram 切出的二字三字词，取并集。
    jieba 能切出「循环队列」这种完整术语，n-gram 能保住「队满」「判空」这类搭配，
    合起来比单独用任一种都稳。
    """
    tokens = _tokenize_jieba(text)
    seen = set(tokens)
    for token in _tokenize_ngram(text):
        if token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens


def tokenize(text):
    """把一段文本切成检索用的词元列表。"""
    if not text:
        return []
    if _HAS_JIEBA:
        if TOKENIZER == "jieba":
            return _tokenize_jieba(text)
        if TOKENIZER == "hybrid":
            return _tokenize_hybrid(text)
    return _tokenize_ngram(text)


def _term_tokens(term):
    """
    把同义词表里的一个词变成可匹配的词元。
    两三个字的短词直接当词元（n-gram 切两字词正好能切出来），
    长词交给 tokenize 正常切；单字没有匹配价值，丢掉。
    """
    if not term:
        return []
    tokens = []
    low = term.lower().strip()
    if 2 <= len(low) <= 4 and low not in STOPWORDS:
        tokens.append(low)
    for token in tokenize(low):
        if token not in tokens and token not in STOPWORDS:
            tokens.append(token)
    return tokens


def query_weights(query):
    """
    查询词元及其权重：原词 1.0，同义词表扩出来的 0.55。
    返回 dict，键是词元，值是权重。扩写权重低一档，是为了让"原词命中"永远排在
    "只是意思相近"的前面，不至于扩写反倒把正确答案挤下去。
    """
    weights = {}
    for token in tokenize(query):
        weights[token] = 1.0
    if USE_SYNONYMS:
        for term, weight in synonyms.expansions(query):
            for token in _term_tokens(term):
                if token not in weights:
                    weights[token] = weight
    return weights


def key_score(content):
    """给一段文字打「重点分」：命中的重点词越多，分数越高。"""
    score = 0
    detail = []
    for word in KEY_WORDS:
        if word in content:
            score += 1
            detail.append(word)
    # 长度适中（40~300 字）的段落更像一条完整知识点
    length = len(content)
    if 40 <= length <= 300:
        score += 1
    elif length > 600:
        score -= 1
    return score, detail


def search(knowledge_points, query, top_k=5, min_score=0.0):
    """
    在知识点列表里检索。
    参数 knowledge_points: sqlite3.Row 或 dict 列表，需要包含 content 字段，
    可选 chapter / is_key / source_file。
    返回 [(分数, 覆盖率, 记录), ...]，按分数从高到低。
    """
    query = (query or "").strip()
    if not query or not knowledge_points:
        return []

    q_weights = query_weights(query)
    q_tokens = set(q_weights)
    if not q_tokens:
        # 词元切不出来（比如单个汉字），退化为子串匹配
        result = []
        for kp in knowledge_points:
            if query in kp["content"]:
                result.append((10.0, 1.0, kp))
        return result[:top_k]

    docs = []
    term_freqs = []
    for kp in knowledge_points:
        text = kp["content"] + " " + (kp["chapter"] or "")
        toks = tokenize(text)
        docs.append(kp)
        term_freqs.append(Counter(toks))

    n_docs = len(docs)

    # 计算文档频率 df
    df = Counter()
    for tf in term_freqs:
        for token in set(tf.keys()) & q_tokens:
            df[token] += 1

    total_weight = sum(q_weights.values())
    scored = []
    for kp, tf in zip(docs, term_freqs):
        score = 0.0
        hit_weight = 0.0
        for token, weight in q_weights.items():
            count = tf.get(token, 0)
            if count:
                hit_weight += weight
                # idf：这个词越少见于其他段落，说明越有区分度
                idf = math.log((n_docs + 1) / (df[token] + 1)) + 1.0
                score += weight * (1 + math.log(count)) * idf
        if score <= 0:
            continue

        coverage = hit_weight / total_weight if total_weight else 0.0   # 加权命中比例
        score *= (0.5 + coverage)                # 覆盖率越高越可信

        if query in kp["content"]:               # 整串原样出现，最精准
            score += 5.0
        if kp["chapter"] and query in kp["chapter"]:
            score += 3.0
        if kp["is_key"]:
            score += 0.5

        if score >= min_score:
            scored.append((score, coverage, kp))

    scored.sort(key=lambda item: item[0], reverse=True)

    # 分数明显低于榜首的，多半只是碰巧共用一个常见词，直接丢掉
    if scored and MIN_RATIO > 0 and len(scored) > 1:
        cutoff = scored[0][0] * MIN_RATIO
        scored = [item for item in scored if item[0] >= cutoff]

    return scored[:top_k]


def _match_spans(query, text, min_len=2):
    """
    找出 text 与 query 的最长公共片段位置。
    从 text 的每个位置出发，取能匹配到的最长长度；达到 min_len 才认为是命中。
    这样「空间复杂度」里只会标出【复杂度】，而不会把「间复杂」也框进去。
    """
    q = query.lower()
    t = text.lower()
    n, m = len(t), len(q)
    spans = []
    index = 0
    while index < n:
        best = 0
        for j in range(m):
            if q[j] != t[index]:
                continue
            k = 0
            while index + k < n and j + k < m and q[j + k] == t[index + k]:
                k += 1
            if k > best:
                best = k
        if best >= min_len:
            spans.append((index, index + best))
            index += best
        else:
            index += 1
    return spans


def highlight(text, query, limit=None):
    """把查询词用【】标出来，方便在终端里一眼看到命中位置。"""
    if limit and len(text) > limit:
        text = text[:limit] + "…"
    if not query:
        return text

    spans = _match_spans(query, text)
    if not spans:
        return text

    out = []
    cursor = 0
    for start, end in spans:
        out.append(text[cursor:start])
        out.append("【" + text[start:end] + "】")
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


def extract_keys(knowledge_points, chapter=None, top_n=None):
    """按重点分给知识点排序，返回 [(分数, 命中词, 记录), ...]。"""
    ranked = []
    for kp in knowledge_points:
        if chapter and kp["chapter"] != chapter:
            continue
        score, detail = key_score(kp["content"])
        if kp["is_key"]:
            score += 2          # 手动标记的重点优先
        ranked.append((score, detail, kp))
    ranked.sort(key=lambda item: -item[0])
    return ranked[:top_n] if top_n else ranked


def summarize_chapters(knowledge_points):
    """统计每章有多少条知识点、其中多少条是重点。"""
    stat = {}
    for kp in knowledge_points:
        chapter = kp["chapter"] or "未分章"
        item = stat.setdefault(chapter, {"total": 0, "key": 0, "chars": 0})
        item["total"] += 1
        item["chars"] += len(kp["content"])
        if kp["is_key"]:
            item["key"] += 1
    return stat