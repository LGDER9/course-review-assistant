# -*- coding: utf-8 -*-
"""
eval_retrieval.py —— 检索效果评测

为什么需要这个文件：
    调检索参数时，说"感觉准了一点"没有说服力。这里准备了两组有标准答案的题目，
    量出 Recall@1、Recall@3、MRR 和平均返回条数，改动前后各跑一次就知道有没有真的变好。

两组题目的区别：
    精确查询   用课件里的原词提问（"循环队列 队空队满怎么判断"），考的是能不能找到原文
    改写查询   换一种说法提问（"数组实现的队列表满时怎么判断"），考的是理解能力

三个指标：
    Recall@1  正确答案排在第一条的比例
    Recall@3  正确答案排在前三条的比例 —— 用户一般只看前三条
    MRR       正确答案排名的倒数取平均，排第一得 1 分，排第二得 0.5 分，没召回得 0 分

用法：
    python eval_retrieval.py

评测跑在临时数据库上，不会动你的 review.db。
"""

import tempfile
from pathlib import Path

import db
import demo_data
import search

# 精确查询：贴近课件的原词
EXACT = [
    ("顺序表 随机访问 复杂度", "顺序表是用一段地址连续的存储单元"),
    ("链表 插入删除 时间复杂度", "链表通过指针把在内存中不必连续"),
    ("顺序表和链表有什么区别", "顺序表和链表的区别是常考简答题"),
    ("栈 后进先出", "栈是只允许在一端进行插入和删除的线性表"),
    ("队列 先进先出 FIFO", "队列是只允许在一端插入、在另一端删除"),
    ("循环队列 队空队满怎么判断", "用数组实现队列时会出现假溢出"),
    ("栈的典型应用有哪些", "栈的典型应用有"),
    ("二叉树 第 i 层 最多几个结点", "二叉树是每个结点至多有两棵子树"),
    ("完全二叉树 顺序存储 父子下标", "满二叉树是每一层的结点数都达到最大值"),
    ("已知先序和中序能否确定二叉树", "二叉树的遍历有四种"),
    ("二叉排序树 中序遍历", "二叉排序树又称二叉查找树"),
    ("哈夫曼编码 前缀编码 压缩", "哈夫曼树是带权路径长度"),
    ("邻接矩阵和邻接表的区别", "图的常用存储结构有两种"),
    ("深度优先遍历 广度优先遍历 实现", "图的遍历分为深度优先遍历"),
    ("Prim 和 Kruskal 分别适合什么图", "最小生成树是连通网中边权之和最小"),
    ("Dijkstra 为什么不能处理负权", "Dijkstra 算法用于求单源最短路径"),
    ("拓扑排序 判断有向图有没有环", "拓扑排序针对有向无环图"),
    ("折半查找有什么前提条件", "折半查找又称二分查找"),
    ("哈希表 冲突 装填因子", "哈希表通过哈希函数把关键字"),
    ("快速排序 最坏情况 退化", "快速排序采用分治思想"),
    ("归并排序需要额外空间吗", "归并排序采用分治思想"),
    ("堆排序 空间复杂度", "堆排序利用大根堆或小根堆"),
    ("哪些排序算法是稳定的", "排序算法的稳定性指"),
    ("顺序查找 平均查找长度", "顺序查找从一端开始逐个比较"),
]

# 改写查询：刻意避开原文的用词，模拟"想不起来术语、只能用大白话描述"的情况
PARAPHRASE = [
    ("怎么按下标直接跳到某个元素", "顺序表是用一段地址连续的存储单元"),
    ("两种线性存储方式各自的好坏", "顺序表和链表的区别是常考简答题"),
    ("最后放进去的最先拿出来", "栈是只允许在一端进行插入和删除的线性表"),
    ("先进去的先出来", "队列是只允许在一端插入、在另一端删除"),
    ("数组实现的队列表满了该怎么判断", "用数组实现队列时会出现假溢出"),
    ("求带权路径长度最小的树", "哈夫曼树是带权路径长度"),
    ("稠密图和稀疏图该用哪种存法", "图的常用存储结构有两种"),
    ("把图里的点一层层往外访问", "图的遍历分为深度优先遍历"),
    ("求两点间最短路径又能处理负边", "Dijkstra 算法用于求单源最短路径"),
    ("排序后相等元素的相对顺序会不会变", "排序算法的稳定性指"),
    ("选一个基准把序列分成两部分", "快速排序采用分治思想"),
    ("查找时先和中间那个元素比较", "折半查找又称二分查找"),
]


def prepare_data():
    """在临时数据库里准备一份演示数据，返回知识点列表。"""
    tmpdir = Path(tempfile.mkdtemp(prefix="review_eval_"))
    db.DB_PATH = tmpdir / "eval.db"
    db.init_db()
    demo_data.load_demo(force=True)
    book = db.get_textbook(demo_data.BOOK_CODE)
    return db.list_knowledge(book["id"])


def evaluate(rows, qa):
    """跑一遍题目，返回 (Recall@1, Recall@3, MRR, 平均返回条数)。"""
    hits1 = hits3 = 0
    mrr = 0.0
    returned = 0

    for query, marker in qa:
        results = search.search(rows, query, top_k=5)
        returned += len(results)
        rank = 0
        for index, (_, _, kp) in enumerate(results, start=1):
            if marker in kp["content"]:
                rank = index
                break
        if rank == 1:
            hits1 += 1
        if 1 <= rank <= 3:
            hits3 += 1
        mrr += 1.0 / rank if rank else 0.0

    total = len(qa)
    return hits1 / total, hits3 / total, mrr / total, returned / total


def main():
    rows = prepare_data()
    print(f"知识点库：{len(rows)} 条　jieba 可用：{'是' if search._HAS_JIEBA else '否'}")
    print("说明：平均返回条数越少，说明过滤掉的无用结果越多，界面越干净。")

    configs = [("ngram", "ngram"), ("jieba", "jieba"), ("hybrid", "hybrid")]
    if not search._HAS_JIEBA:
        configs = configs[:1]

    for set_name, qa in (("精确查询", EXACT), ("改写查询", PARAPHRASE)):
        print(f"\n{'=' * 84}")
        print(f"  {set_name}（{len(qa)} 题）")
        print(f"{'=' * 84}")
        print(f"  {'分词方式':<10}{'噪声过滤':<12}{'同义词':<8}{'Recall@1':>10}{'Recall@3':>10}"
              f"{'MRR':>8}{'平均条数':>10}")
        print(f"  {'-' * 80}")

        for mode_name, mode in configs:
            search.TOKENIZER = mode
            for ratio in (0.0, 0.15):
                search.MIN_RATIO = ratio
                for use_syn in (False, True):
                    search.USE_SYNONYMS = use_syn
                    r1, r3, mrr, avg = evaluate(rows, qa)
                    tag = "关闭" if ratio == 0 else f"低于{int(ratio * 100)}%丢弃"
                    syn = "扩写" if use_syn else "—"
                    print(f"  {mode_name:<10}{tag:<12}{syn:<8}{r1 * 100:9.1f}%{r3 * 100:9.1f}%"
                          f"{mrr:8.3f}{avg:10.2f}")

    search.TOKENIZER = "hybrid"
    search.MIN_RATIO = 0.15
    search.USE_SYNONYMS = True


if __name__ == "__main__":
    main()