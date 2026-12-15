# -*- coding: utf-8 -*-
"""paper.py 的用例：最大余数分配、库存不足的提示、满分凑成 100、卷面顺序、题图导出。"""

import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
import db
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


class ScoreListTest(unittest.TestCase):
    """卷面每题的分值：加起来必须正好 100，零头落在最后一题。"""

    def test_scores_add_up(self):
        for total in range(1, 16):
            per, last, _full = paper.score_plan(total)
            scores = paper.score_list({"total": total, "per_score": per, "last_score": last})
            self.assertEqual(len(scores), total)
            self.assertAlmostEqual(sum(scores), 100.0, places=1)
            self.assertEqual(scores[-1], last)

    def test_empty(self):
        self.assertEqual(paper.score_list({"total": 0, "per_score": 0, "last_score": 0}), [])


class PaperResultTest(support.DemoDataTest):
    """模拟卷成绩：按时间倒序取、字段原样存回来。"""

    def test_newest_first(self):
        db.add_paper_result(self.book_id, 60, 100, 6, 10, 300)
        db.add_paper_result(self.book_id, 85, 100, 9, 10, 240)
        rows = db.paper_results(self.book_id)
        self.assertEqual([row["earned"] for row in rows], [85, 60])
        self.assertEqual(rows[0]["correct"], 9)
        self.assertEqual(rows[0]["seconds"], 240)

    def test_limit(self):
        for index in range(7):
            db.add_paper_result(self.book_id, index, 100, index, 10, 60)
        self.assertEqual(len(db.paper_results(self.book_id, limit=5)), 5)

    def test_other_book_not_mixed(self):
        db.add_paper_result(self.book_id, 70, 100, 7, 10, 60)
        db.add_paper_result(self.book_id + 99, 90, 100, 9, 10, 60)
        rows = db.paper_results(self.book_id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["earned"], 70)


class PaperImageTest(support.TempDBTest):
    """模拟卷导出题图：Markdown 插链接、纯文本写占位、图片改名防重。"""

    def setUp(self):
        super().setUp()
        self.img_dir = self.tmpdir / "images"
        self.img_dir.mkdir()
        (self.img_dir / "page_1.png").write_bytes(b"fake-png")

    def _paper(self, image="images/page_1.png"):
        row = {"id": 1, "question": "如图，求加速度。", "options": "", "answer": "a = g(sinθ-μcosθ)",
               "explanation": "", "image": image, "qtype": "计算", "chapter": "第2章"}
        return {"sections": [("计算", [row])], "notes": [], "total": 1,
                "per_score": 100.0, "last_score": 100.0, "full_score": 100}

    def test_markdown_links_copied_image(self):
        out = self.tmpdir / "卷子.md"
        saved, count = paper.export_paper(out, self._paper(), "PH-101", "大学物理")
        text = Path(saved).read_text(encoding="utf-8")
        self.assertEqual(count, 1)
        self.assertIn("![配图](卷子_图片/01_page_1.png)", text)
        self.assertTrue((self.tmpdir / "卷子_图片" / "01_page_1.png").exists())

    def test_text_uses_placeholder(self):
        out = self.tmpdir / "卷子.txt"
        saved, count = paper.export_paper(out, self._paper(), "PH-101", "大学物理")
        text = Path(saved).read_text(encoding="utf-8")
        self.assertEqual(count, 1)
        self.assertIn("[配图：卷子_图片/01_page_1.png]", text)
        self.assertNotIn("![配图]", text)

    def test_no_image_means_no_folder(self):
        out = self.tmpdir / "空卷.md"
        _saved, count = paper.export_paper(out, self._paper(image=""), "PH-101", "大学物理")
        self.assertEqual(count, 0)
        self.assertFalse((self.tmpdir / "空卷_图片").exists())

    def test_missing_file_is_skipped(self):
        out = self.tmpdir / "缺图.md"
        _saved, count = paper.export_paper(out, self._paper(image="images/none.png"),
                                           "PH-101", "大学物理")
        self.assertEqual(count, 0)

    def test_same_basename_does_not_overwrite(self):
        (self.img_dir / "page_2.png").write_bytes(b"second")
        first = {"id": 1, "question": "q1", "options": "", "answer": "a1", "explanation": "",
                 "image": "images/page_1.png", "qtype": "计算", "chapter": ""}
        second = dict(first, id=2, image="images/page_2.png")
        data = {"sections": [("计算", [first, second])], "notes": [], "total": 2,
                "per_score": 50.0, "last_score": 50.0, "full_score": 100}
        _saved, count = paper.export_paper(self.tmpdir / "两题.md", data, "PH-101", "大学物理")
        self.assertEqual(count, 2)
        names = sorted(p.name for p in (self.tmpdir / "两题_图片").iterdir())
        self.assertEqual(names, ["01_page_1.png", "02_page_2.png"])


if __name__ == "__main__":
    unittest.main()