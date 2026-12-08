# -*- coding: utf-8 -*-
"""paper.py 的用例：最大余数分配、库存不足的提示、满分凑成 100、卷面顺序。"""

import unittest

import _bootstrap  # noqa: F401
import paper
import support


class AllocateTest(unittest.TestCase):
    def test_plain_ratio(self):
        counts, notes = paper.allocate({"填空": 30, "简答": 70}, 10,
                                       {"填空": 99, "简答": 99})
        self.assertEqual(counts, {"填空": 3, "简答": 7})
        self.assertEqual(notes, [])

    def test_sum_always_equals_total(self):
        """最大余数法的作用：3:3:4 分 10 道题，不能出现 9 道或 11 道。"""
        counts, _notes = paper.allocate({"选择": 3, "判断": 3, "填空": 4}, 10,
                                        {"选择": 99, "判断": 99, "填空": 99})
        self.assertEqual(sum(counts.values()), 10)
        self.assertEqual(sorted(counts.values()), [3, 3, 4])

    def test_sum_equals_total_for_awkward_ratios(self):
        for total in (7, 11, 13):
            counts, _notes = paper.allocate({"填空": 1, "简答": 1, "论述": 1}, total,
                                            {"填空": 99, "简答": 99, "论述": 99})
            self.assertEqual(sum(counts.values()), total)

    def test_stock_limit_moves_quota_and_warns(self):
        counts, notes = paper.allocate({"填空": 30, "简答": 70}, 10,
                                       {"填空": 2, "简答": 20})
        self.assertEqual(counts["填空"], 2)          # 只有 2 道，出不了 3 道
        self.assertEqual(sum(counts.values()), 10)   # 名额挪给简答
        self.assertTrue(any("只有 2 道" in note for note in notes))

    def test_not_enough_stock_at_all(self):
        counts, notes = paper.allocate({"填空": 50, "简答": 50}, 10,
                                       {"填空": 2, "简答": 3})
        self.assertEqual(sum(counts.values()), 5)
        self.assertTrue(any("出不满 10 道" in note for note in notes))

    def test_zero_total_returns_empty(self):
        counts, notes = paper.allocate({"填空": 100}, 0, {"填空": 5})
        self.assertEqual(sum(counts.values()), 0)
        self.assertTrue(notes)

    def test_type_not_in_stock_is_ignored(self):
        counts, _notes = paper.allocate({"填空": 50, "选择": 50}, 4, {"填空": 10})
        self.assertEqual(counts["选择"], 0)
        self.assertEqual(counts["填空"], 4)


class ScorePlanTest(unittest.TestCase):
    def test_remainder_goes_to_last_question(self):
        per, last, full = paper.score_plan(3)
        self.assertEqual(per, 33.3)
        self.assertEqual(last, 33.4)
        self.assertEqual(full, 100)

    def test_scores_add_up_to_one_hundred(self):
        for total in range(1, 31):
            per, last, full = paper.score_plan(total)
            self.assertAlmostEqual(per * (total - 1) + last, 100.0, places=1)
            self.assertEqual(full, 100)

    def test_zero(self):
        self.assertEqual(paper.score_plan(0), (0, 0, 0))


class OrderTest(unittest.TestCase):
    def test_paper_order(self):
        self.assertLess(paper.order_key("选择题"), paper.order_key("填空题"))
        self.assertLess(paper.order_key("填空题"), paper.order_key("简答题"))
        self.assertLess(paper.order_key("简答题"), paper.order_key("论述题"))
        self.assertEqual(paper.order_key("没见过的题型"), len(paper.ORDER))


class GenerateTest(support.DemoDataTest):
    def test_generate_uses_real_stock(self):
        result = paper.generate(self.book_id, 8, {"填空": 3, "简答": 7}, seed=1)
        self.assertEqual(sum(len(picks) for _t, picks in result["sections"]), result["total"])
        self.assertLessEqual(result["total"], 8)
        self.assertTrue(result["sections"])

    def test_same_seed_same_paper(self):
        first = paper.generate(self.book_id, 5, {"简答": 100}, seed=42)
        second = paper.generate(self.book_id, 5, {"简答": 100}, seed=42)
        self.assertEqual([q["id"] for _t, picks in first["sections"] for q in picks],
                         [q["id"] for _t, picks in second["sections"] for q in picks])

    def test_no_question_repeated_in_one_paper(self):
        result = paper.generate(self.book_id, 10, {"填空": 30, "简答": 70}, seed=7)
        ids = [q["id"] for _t, picks in result["sections"] for q in picks]
        self.assertEqual(len(ids), len(set(ids)))

    def test_markdown_contains_answer_section(self):
        result = paper.generate(self.book_id, 4, {"简答": 100}, seed=3)
        text = paper.to_markdown(result, "DS-001", "数据结构（C 语言版）")
        self.assertIn("## 参考答案与解析", text)
        self.assertIn("满分：100 分", text)


if __name__ == "__main__":
    unittest.main()