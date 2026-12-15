# -*- coding: utf-8 -*-
"""
test_wrong_book.py —— 错题本：连续答对两次才移出

只对一次就移出是“假掌握”：刚看完答案、或者蒙对，第二天再做还是不会。
所以这里把「错 → 对 → 对」这条路径钉死，避免以后为了“看起来清爽”又改回去。
"""

import unittest

import _bootstrap  # noqa: F401
import db
from support import DemoDataTest


class WrongBookTest(DemoDataTest):
    def setUp(self):
        super().setUp()
        self.ex_id = db.add_exercise(
            self.book_id, "顺序表的随机访问复杂度是多少？", "O(1)",
            chapter="第1章 线性表", qtype="简答")

    def _answer(self, ok):
        db.record_attempt(self.ex_id, "O(1)" if ok else "O(n)", 1 if ok else 0)

    def _ids(self):
        return [row["id"] for row in db.wrong_book(self.book_id)]

    def _mastered_ids(self):
        return [row["id"] for row in db.wrong_book_mastered(self.book_id)]

    def test_never_attempted_is_not_in_book(self):
        self.assertNotIn(self.ex_id, self._ids())

    def test_first_try_correct_is_not_in_book(self):
        self._answer(True)
        self.assertNotIn(self.ex_id, self._ids())

    def test_wrong_answer_enters_book(self):
        self._answer(False)
        self.assertIn(self.ex_id, self._ids())

    def test_one_correct_answer_does_not_clear_it(self):
        self._answer(False)
        self._answer(True)
        self.assertIn(self.ex_id, self._ids())
        row = [r for r in db.wrong_book(self.book_id) if r["id"] == self.ex_id][0]
        self.assertEqual(row["last_ok"], 1, "要能标出“上次答对，再对一次就移出”")

    def test_two_correct_in_a_row_clears_it(self):
        self._answer(False)
        self._answer(True)
        self._answer(True)
        self.assertNotIn(self.ex_id, self._ids())

    def test_cleared_question_shows_up_as_mastered(self):
        """移出错题本不等于消失：已攻克列表里要能回看这道题。"""
        for ok in (False, True, True):
            self._answer(ok)
        self.assertIn(self.ex_id, self._mastered_ids())
        row = [r for r in db.wrong_book_mastered(self.book_id) if r["id"] == self.ex_id][0]
        self.assertEqual(row["tries"], 3)
        self.assertEqual(row["last_ok"], 1)

    def test_still_mastered_after_third_correct(self):
        for ok in (False, True, True, True):
            self._answer(ok)
        self.assertEqual(self._mastered_ids().count(self.ex_id), 1)

    def test_wrong_after_mastered_leaves_history(self):
        for ok in (False, True, True, False):
            self._answer(ok)
        self.assertNotIn(self.ex_id, self._mastered_ids())
        self.assertIn(self.ex_id, self._ids())

    def test_wrong_again_after_two_correct_comes_back(self):
        for ok in (False, True, True, False):
            self._answer(ok)
        self.assertIn(self.ex_id, self._ids())


class DeleteExerciseTest(DemoDataTest):
    """题库管理删题：题目和它的作答记录要一起消失，不能留孤立的 attempt。"""

    def test_delete_removes_attempts(self):
        ex_id = db.add_exercise(self.book_id, "临时题", "答案", qtype="简答")
        db.record_attempt(ex_id, "错", 0)
        db.record_attempt(ex_id, "对", 1)
        self.assertTrue(db.delete_exercise(ex_id))
        with db.get_conn() as conn:
            left = conn.execute("SELECT COUNT(*) FROM attempt WHERE exercise_id = ?",
                                (ex_id,)).fetchone()[0]
        self.assertEqual(left, 0)

    def test_delete_unknown_returns_false(self):
        self.assertFalse(db.delete_exercise(999999))


if __name__ == "__main__":
    unittest.main()