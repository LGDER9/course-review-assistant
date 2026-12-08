# -*- coding: utf-8 -*-
"""grading.py 的用例：要点切分、覆盖度、三档判定、可读明细。

判分基于字面覆盖，用例只锁「行为是否符合设计」，不去追具体的百分比数字——
阈值将来调了，这些用例仍然成立。
"""

import unittest

import _bootstrap  # noqa: F401
import grading

STACK_REF = ("栈是只允许在一端进行插入和删除的线性表；"
             "特点是后进先出，最后入栈的元素最先出栈")


class SplitPointsTest(unittest.TestCase):
    def test_split_by_semicolon(self):
        points = grading.split_points(STACK_REF)
        self.assertEqual(len(points), 2)
        self.assertTrue(points[0].startswith("栈是只允许"))
        self.assertTrue(points[1].startswith("特点是后进先出"))

    def test_split_by_number_marker(self):
        points = grading.split_points("① 顺序表可随机访问；② 链表插入删除快")
        self.assertEqual(len(points), 2)

    def test_short_fragments_are_dropped(self):
        points = grading.split_points("如下；栈是只允许在一端插入和删除的线性表")
        self.assertEqual(len(points), 1)

    def test_points_are_capped(self):
        text = "；".join(f"第{n}个要点是把某个概念完整解释清楚" for n in range(1, 11))
        self.assertLessEqual(len(grading.split_points(text)), grading.MAX_POINTS)

    def test_empty_reference_gives_no_points(self):
        self.assertEqual(grading.split_points(""), [])


class GradeTest(unittest.TestCase):
    def test_missing_reference(self):
        result = grading.grade("随便答点", "")
        self.assertEqual(result["verdict"], "没法判")
        self.assertEqual(result["correct"], 0)
        self.assertEqual(result["ratio"], 0.0)

    def test_full_answer_is_marked_correct(self):
        result = grading.grade(STACK_REF, STACK_REF)
        self.assertEqual(result["verdict"], "对")
        self.assertEqual(result["correct"], 1)
        self.assertGreaterEqual(result["ratio"], 0.9)

    def test_partial_answer_is_not_wrong(self):
        """答得短但意思对，不能判成「覆盖不足」，这是阈值 0.20 的意义。"""
        result = grading.grade("只能在一端插入和删除，后进先出", STACK_REF)
        self.assertIn(result["verdict"], ("对", "大致对"))
        self.assertEqual(result["correct"], 1)

    def test_unrelated_answer_is_low(self):
        result = grading.grade("不知道", STACK_REF)
        self.assertEqual(result["verdict"], "覆盖不足")
        self.assertEqual(result["correct"], 0)

    def test_ratio_stays_in_range(self):
        for answer in ("", "不知道", "栈", STACK_REF, "栈" * 200):
            ratio = grading.grade(answer, STACK_REF)["ratio"]
            self.assertGreaterEqual(ratio, 0.0)
            self.assertLessEqual(ratio, 1.0)

    def test_leak_is_short_and_unique(self):
        result = grading.grade("栈是一种线性表", STACK_REF)
        self.assertLessEqual(len(result["leak"]), 8)
        self.assertEqual(len(result["leak"]), len(set(result["leak"])))

    def test_synonym_bridges_paraphrase(self):
        """「有环」和「回路」是同一件事，靠同义词表接上，不加会掉到「覆盖不足」。"""
        reference = "若拓扑排序无法输出全部顶点，说明图中存在回路"
        answer = "一直删入度为 0 的顶点，删不完就说明有环"
        self.assertGreater(grading.grade(answer, reference)["ratio"], 0.0)

    def test_detail_points_have_hits_and_miss(self):
        result = grading.grade("栈是只允许在一端插入和删除的线性表", STACK_REF)
        self.assertTrue(result["points"])
        for item in result["points"]:
            self.assertIn("text", item)
            self.assertIn("hits", item)
            self.assertIn("miss", item)


class DescribeTest(unittest.TestCase):
    def test_describe_is_readable(self):
        text = grading.describe(grading.grade("只能在一端插入和删除", STACK_REF))
        self.assertIn("覆盖度", text)
        self.assertIn("要点1", text)

    def test_describe_reason_when_ungradable(self):
        self.assertEqual(grading.describe(grading.grade("x", "")), "这道题没有参考答案")


if __name__ == "__main__":
    unittest.main()