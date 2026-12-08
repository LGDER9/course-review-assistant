# -*- coding: utf-8 -*-
"""synonyms.py 和 search.py 的用例：扩写权重、原词优先、检索排序与降噪。

这两个模块是一套东西：同义词负责「换个说法也能对上」，search 负责让扩写词
不能压过原词。所以放在一个文件里检查它们配合的结果。
"""

import unittest

import _bootstrap  # noqa: F401
import search
import synonyms

DOCS = [
    {"content": "顺序表是用一段地址连续的存储单元依次存放数据元素的线性表，可以按下标随机访问。",
     "chapter": "第1章", "is_key": 1},
    {"content": "用数组实现循环队列时会出现假溢出：队尾指针已经到达数组末端，但数组前面还有空位。解决办法是把数组看成首尾相接的环。",
     "chapter": "第2章", "is_key": 0},
    {"content": "栈是只允许在一端进行插入和删除的线性表，特点是后进先出。",
     "chapter": "第2章", "is_key": 1},
    {"content": "折半查找要求表必须有序并且采用顺序存储，因为要按下标直接访问中间位置的元素。",
     "chapter": "第5章", "is_key": 1},
]


class ExpansionTest(unittest.TestCase):
    def test_known_group_expands(self):
        terms = dict(synonyms.expansions("二分查找"))
        self.assertIn("折半查找", terms)
        self.assertEqual(terms["折半查找"], synonyms.WEIGHT)

    def test_terms_already_in_query_are_skipped(self):
        terms = dict(synonyms.expansions("折半查找"))
        self.assertNotIn("折半查找", terms)

    def test_no_match_gives_nothing(self):
        self.assertEqual(synonyms.expansions("完全无关的一句话"), [])

    def test_matched_groups_deduped(self):
        groups = synonyms.matched_groups("栈和队列的区别")
        self.assertEqual(len(groups), len(set(groups)))
        self.assertGreaterEqual(len(groups), 3)   # 栈、队列、区别

    def test_describe_mentions_expansion(self):
        self.assertIn("按同义词扩展", synonyms.describe("按下标直接跳到某个元素"))

    def test_user_file_format(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synonyms.txt"
            path.write_text("# 注释\n线性表|线性结构|线性关系\n只有一个词\n",
                            encoding="utf-8")
            groups = synonyms.load_user_groups(path)
            self.assertEqual(groups, [("线性表", "线性结构", "线性关系")])

    def test_missing_user_file_is_not_an_error(self):
        self.assertEqual(synonyms.load_user_groups("/no/such/file.txt"), [])


class QueryWeightTest(unittest.TestCase):
    def test_original_weight_is_one(self):
        weights = search.query_weights("循环队列")
        self.assertEqual(weights.get("循环"), 1.0)

    def test_expanded_weight_is_lower(self):
        """扩写词的权重必须严格小于原词，否则同义词会把正确结果挤下去。"""
        weights = search.query_weights("按下标跳到某个元素")
        self.assertLess(synonyms.WEIGHT, 1.0)
        self.assertIn(synonyms.WEIGHT, weights.values())

    def test_synonyms_can_be_switched_off(self):
        old = search.USE_SYNONYMS
        try:
            search.USE_SYNONYMS = False
            weights = search.query_weights("按下标跳到某个元素")
            self.assertNotIn(synonyms.WEIGHT, weights.values())
        finally:
            search.USE_SYNONYMS = old


class SearchTest(unittest.TestCase):
    def test_exact_query_hits_first(self):
        results = search.search(DOCS, "循环队列")
        self.assertTrue(results)

    def test_empty_query_returns_nothing(self):
        self.assertEqual(search.search(DOCS, "   "), [])
        self.assertEqual(search.search([], "栈"), [])

    def test_specific_term_beats_shared_term(self):
        results = search.search(DOCS, "折半查找")
        self.assertTrue(results)
        self.assertIn("折半查找", results[0][2]["content"])

    def test_noise_filter_keeps_list_short(self):
        """「循环队列」只该命中讲假溢出的那条，所有含「队列」的都要被噪声过滤挡掉。"""
        results = search.search(DOCS, "循环队列", top_k=5)
        self.assertLessEqual(len(results), 2)
        self.assertIn("假溢出", results[0][2]["content"])

    def test_synonym_bridges_paraphrase(self):
        """「索引」这个词四段原文里一个都没有，只能靠同义词扩成「随机访问」才找得到。"""
        results = search.search(DOCS, "索引")
        self.assertTrue(results)
        self.assertIn("随机访问", results[0][2]["content"])

    def test_paraphrase_fails_when_synonyms_off(self):
        """关掉同义词就该搜不到——这条用例证明上面的命中是同义词带来的，不是碰巧。"""
        old = search.USE_SYNONYMS
        try:
            search.USE_SYNONYMS = False
            self.assertEqual(search.search(DOCS, "索引"), [])
        finally:
            search.USE_SYNONYMS = old

    def test_top_k_is_respected(self):
        results = search.search(DOCS, "线性表", top_k=1)
        self.assertEqual(len(results), 1)

    def test_score_is_descending(self):
        results = search.search(DOCS, "队列")
        self.assertTrue(results)
        scores = [item[0] for item in results]
        self.assertEqual(scores, sorted(scores, reverse=True))


class KeyScoreTest(unittest.TestCase):
    def test_signal_words_count(self):
        score, detail = search.key_score("栈的定义与特点：后进先出，典型应用是函数调用。")
        self.assertGreaterEqual(score, 2)
        self.assertTrue(detail)

    def test_long_paragraph_penalised(self):
        long_text = "栈" * 801
        self.assertLess(search.key_score(long_text)[0], search.key_score("栈" * 100)[0])


if __name__ == "__main__":
    unittest.main()