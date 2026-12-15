# -*- coding: utf-8 -*-
"""
test_bank.py —— 题库管理：改题不丢记录，章节小测要真的只练这一章

这两块都容易“看起来对、用起来错”：
- 改题如果先删后插，作答记录和错题状态会一起没；用户第二天打开统计页就发现正确率变了。
- 空章节在库里存的是空字符串，筛选时很容易被当成“不过滤”，结果点「未分章」
  练的是整本书。
"""

import unittest

import _bootstrap  # noqa: F401
import db
from support import DemoDataTest


class UpdateExerciseTest(DemoDataTest):
    def setUp(self):
        super().setUp()
        self.ex_id = db.add_exercise(
            self.book_id, "旧题干：栈的特点？", "后进先出", chapter="第3章 栈和队列",
            qtype="简答", options="", explanation="旧解析")
        db.record_attempt(self.ex_id, "先进先出", 0)
        db.record_attempt(self.ex_id, "后进先出", 1)

    def _row(self):
        return [row for row in db.list_exercises(self.book_id) if row["id"] == self.ex_id][0]

    def test_fields_are_updated(self):
        db.update_exercise(self.ex_id, "新题干：队列的特点？", "先进先出",
                           "第3章 栈和队列", "简答", "", "新解析")
        row = self._row()
        self.assertEqual(row["question"], "新题干：队列的特点？")
        self.assertEqual(row["answer"], "先进先出")
        self.assertEqual(row["explanation"], "新解析")

    def test_attempts_are_kept(self):
        before = db.total_attempts(self.book_id)
        db.update_exercise(self.ex_id, "新题干", "新答案", "第3章 栈和队列", "简答", "", "")
        after = db.total_attempts(self.book_id)
        self.assertEqual(before, after, "改题不该动做题记录")

    def test_wrong_state_is_kept(self):
        self.assertIn(self.ex_id, [r["id"] for r in db.wrong_book(self.book_id)])
        db.update_exercise(self.ex_id, "新题干", "新答案", "第3章 栈和队列", "简答", "", "")
        self.assertIn(self.ex_id, [r["id"] for r in db.wrong_book(self.book_id)],
                      "改个错别字不该把错题洗白")


class ChapterDrillTest(DemoDataTest):
    def setUp(self):
        super().setUp()
        self.chapter = "第1章 线性表"
        self.right = db.add_exercise(self.book_id, "顺序表按下标访问的复杂度？", "O(1)",
                                     chapter=self.chapter, qtype="简答")
        self.wrong = db.add_exercise(self.book_id, "顺序表插入的复杂度？", "O(n)",
                                     chapter=self.chapter, qtype="简答")
        db.record_attempt(self.right, "O(1)", 1)
        db.record_attempt(self.wrong, "O(1)", 0)

    def test_wrong_question_comes_first(self):
        rows = db.chapter_drill(self.book_id, self.chapter, size=1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], self.wrong, "这章正确率低，先练做错的那道")

    def test_only_this_chapter(self):
        db.add_exercise(self.book_id, "别章的题", "答案", chapter="第9章 图", qtype="简答")
        rows = db.chapter_drill(self.book_id, self.chapter, size=10)
        self.assertTrue(rows)
        self.assertTrue(all(r["chapter"] == self.chapter for r in rows))

    def test_size_is_capped(self):
        for i in range(6):
            db.add_exercise(self.book_id, f"补题 {i}", "答案", chapter=self.chapter,
                            qtype="简答")
        self.assertEqual(len(db.chapter_drill(self.book_id, self.chapter, size=3)), 3)

    def test_blank_chapter_does_not_fall_back_to_whole_book(self):
        blank = db.add_exercise(self.book_id, "没分章的题", "答案", chapter="", qtype="简答")
        rows = db.chapter_drill(self.book_id, "未分章", size=10)
        self.assertEqual([r["id"] for r in rows], [blank],
                         "「未分章」必须只出空章节的题，不能变成全书随机")

    def test_overview_lists_never_practiced_chapter(self):
        db.add_exercise(self.book_id, "没练过的章节的题", "答案", chapter="第7章 查找",
                        qtype="简答")
        rows = {row["chapter"]: row for row in db.chapter_overview(self.book_id)}
        self.assertIn("第7章 查找", rows)
        self.assertEqual(rows["第7章 查找"]["total"], 0)
        self.assertEqual(rows["第7章 查找"]["bank"], 1)
        self.assertEqual(rows[self.chapter]["total"], 2, "练过的章节要带作答数")

    def test_unfiled_chapter_filter_works_in_quiz_queries(self):
        blank = db.add_exercise(self.book_id, "没分章的题", "答案", chapter="", qtype="简答")
        self.assertEqual([r["id"] for r in db.list_exercises(self.book_id, "未分章")], [blank])
        self.assertEqual(db.count_exercises(self.book_id, "未分章"), 1)
        self.assertEqual([r["id"] for r in db.random_exercises(self.book_id, 5, "未分章")],
                         [blank])

    def test_empty_chapter_returns_nothing(self):
        self.assertEqual(db.chapter_drill(self.book_id, "第99章 不存在", size=5), [])


if __name__ == "__main__":
    unittest.main()