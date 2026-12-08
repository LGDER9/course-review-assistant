# -*- coding: utf-8 -*-
"""
synonyms.py —— 同义词表（用于查询扩写）

为什么需要它：
    本项目的检索是关键词匹配，学生想不起来术语、只用大白话提问时（"最后放进去的最先拿出来"），
    词完全对不上，就搜不到。加一张同义词表，把查询里的词扩成课件里的说法，能补上一部分召回。

为什么不做成语义向量：
    向量检索要额外的模型和依赖，课前装不好就演示不了；同义词表是纯数据，离线可跑、可解释，
    改完能立刻在 eval_retrieval.py 的数字上看到效果。表覆盖不到的说法仍然搜不到——
    这正是"AI 查询改写"值得接的地方，但它不是必须的。

怎么自己加：
    往 GROUPS 里加一行元组，元组里的词被当作"同一个意思"，检索时互相扩写。
    想给某门课单独加，也可以在 data/synonyms.txt 里一行写一组、用 | 分隔（见 load_user_groups）。
"""

from pathlib import Path

# 扩写词的权重：低于原词（1.0），避免同义词把原词的结果挤到后面
WEIGHT = 0.55

# 一组里的词视为同义；顺序无所谓，短词、术语、英文缩写都可以放一起
GROUPS = [
    # ---- 线性表 ----
    ("顺序表", "数组", "顺序存储", "连续存储"),
    ("链表", "链式存储", "单链表", "结点"),
    ("存储方式", "存储结构", "存储方法", "存法"),
    ("随机访问", "下标", "索引", "直接访问"),
    ("插入", "添加", "增加"),
    ("删除", "移除", "删掉"),
    ("区别", "差别", "不同", "差异", "好坏", "优缺点"),
    # ---- 栈与队列 ----
    ("栈", "堆栈", "后进先出", "先进后出", "LIFO"),
    ("队列", "先进先出", "FIFO"),
    ("循环队列", "环形队列"),
    ("队空", "空队列"),
    ("队满", "满队列", "假溢出"),
    ("出栈", "退栈", "弹出"),
    ("入栈", "压栈", "进栈"),
    # ---- 树 ----
    ("遍历", "周游"),
    ("先序", "前序", "先根"),
    ("中序", "中根"),
    ("后序", "后根"),
    ("层序", "按层"),
    ("哈夫曼", "霍夫曼", "Huffman", "最优二叉树"),
    ("二叉排序树", "二叉查找树", "BST"),
    ("完全二叉树", "满二叉树"),
    # ---- 图 ----
    ("邻接矩阵", "矩阵表示"),
    ("邻接表", "链表表示"),
    ("最小生成树", "MST", "Prim", "Kruskal"),
    ("最短路径", "Dijkstra", "单源最短路径"),
    ("拓扑排序", "AOV", "有向无环图"),
    ("回路", "有环", "成环", "环路"),
    ("深度优先", "DFS"),
    ("广度优先", "BFS"),
    # ---- 查找 ----
    ("折半查找", "二分查找", "binary search"),
    ("哈希表", "散列表", "散列"),
    ("装填因子", "负载因子"),
    ("平均查找长度", "ASL"),
    # ---- 排序 ----
    ("快速排序", "快排"),
    ("归并排序", "二路归并"),
    ("堆排序", "大根堆", "小根堆"),
    ("稳定性", "稳定", "顺序会不会变"),
    # ---- 通用 ----
    ("时间复杂度", "复杂度", "O(n)"),
    ("空间复杂度", "额外空间"),
    ("定义", "概念", "含义"),
    ("特点", "性质", "特征"),
    ("应用", "用途", "用处", "典型应用"),
    ("优缺点", "优点", "缺点", "好处", "坏处"),
]

USER_FILE = Path(__file__).resolve().parent / "data" / "synonyms.txt"


def load_user_groups(path=USER_FILE):
    """
    读用户自己加的同义词，一行一组，用 | 分隔，例如：
        线性表|线性结构|线性关系
    文件不存在就返回空列表，不报错。
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    groups = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        terms = [item.strip() for item in line.split("|") if item.strip()]
        if len(terms) >= 2:
            groups.append(tuple(terms))
    return groups


def all_groups():
    """内置表 + 用户自定义表。"""
    return GROUPS + load_user_groups()


def matched_groups(query):
    """找出查询里出现了哪些同义词组（一个组只算一次）。"""
    if not query:
        return []
    low = query.lower()
    hits = []
    for group in all_groups():
        for term in group:
            if term.lower() in low:
                hits.append(group)
                break
    return hits


def expansions(query):
    """
    查询的扩写词，返回 [(词, 权重), ...]。
    已经在查询里出现过的词不再重复给。
    """
    if not query:
        return []
    low = query.lower()
    result = []
    seen = set()
    for group in matched_groups(query):
        for term in group:
            if term.lower() in low or term in seen:
                continue
            seen.add(term)
            result.append((term, WEIGHT))
    return result


def describe(query):
    """把扩写结果写成人话，命令行和界面里用来解释"为什么搜到了这条"。"""
    items = expansions(query)
    if not items:
        return ""
    words = "、".join(term for term, _ in items[:6])
    more = "…" if len(items) > 6 else ""
    return f"按同义词扩展：{words}{more}"


if __name__ == "__main__":
    print(f"内置同义词组 {len(GROUPS)} 组，用户自定义 {len(load_user_groups())} 组")
    for demo in ("最后放进去的最先拿出来", "怎么按下标直接跳到某个元素", "二分查找"):
        print(f"\n查询：{demo}")
        print("  " + (describe(demo) or "（没有可扩写的词）"))