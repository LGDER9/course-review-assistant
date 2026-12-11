# -*- coding: utf-8 -*-
"""
test_undo_and_trend.py —— 「撤销上一次」回滚与近 7 天复习量

这两个功能最容易出的错不是崩，而是错得安静：
撤销时少写回一个字段，卡片就会莫名其妙地提前到期；
统计少补零，柱状图就会把没复习的那天整根吃掉。所以逐项对齐。
"""

import unittest
from datetime import date, timedelta

import _bootstrap  # noqa: F401
import db
from support import DemoDataTest


class RevertReviewTest(DemoDataTest):
    def setUp(self):
        super().setUp()
        self.kp_id = db.due_points(self.book_id, limit=1)[0]["id"]

    def _snapshot(self):
        kp = db.get_knowledge(self.kp_id)
        return {key: kp[key] for key in
                ("ease", "interval_days", "reps", "due_date", "last_review")}

    def test_grade_then_revert_restores_every_field(self):
        before = self._snapshot()
        db.apply_review(self.kp_id, 3)
        after = self._snapshot()
        self.assertNotEqual(before["interval_days"], after["interval_days"])

        db.revert_review(
            self.kp_id, before["ease"], before["interval_days"], before["reps"],
            before["due_date"], before["last_review"])
        self.assertEqual(self._snapshot(), before)

    def test_revert_drops_the_review_row(self):
        before_rows = self._review_rows()
        db.apply_review(self.kp_id, 2)
        self.assertEqual(self._review_rows(), before_rows + 1)

        kp = db.get_knowledge(self.kp_id)
        db.revert_review(self.kp_id, kp["ease"], kp["interval_days"],
                         kp["reps"], kp["due_date"], kp["last_review"])
        self.assertEqual(self._review_rows(), before_rows)

    def test_revert_only_touches_the_latest_row(self):
        # 先正常复习一次当“历史”，撤销时不能把这条也删掉
        db.apply_review(self.kp_id, 3)
        keep = self._review_rows()
        db.apply_review(self.kp_id, 1)
        kp = db.get_knowledge(self.kp_id)
        db.revert_review(self.kp_id, kp["ease"], kp["interval_days"],
                         kp["reps"], kp["due_date"], kp["last_review"])
        self.assertEqual(self._review_rows(), keep)

    def test_card_is_due_again_after_revert(self):
        before = self._snapshot()
        db.apply_review(self.kp_id, 3)      # 记得 → 排到几天后
        kp = db.get_knowledge(self.kp_id)
        db.revert_review(self.kp_id, before["ease"], before["interval_days"],
                         before["reps"], before["due_date"], before["last_review"])
        due_ids = [row["id"] for row in db.due_points(self.book_id, limit=50)]
        self.assertIn(self.kp_id, due_ids)

    def _review_rows(self):
        with db.get_conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM review WHERE kp_id = ?",
                               (self.kp_id,)).fetchone()
        return row["c"]


class ReviewCountsTest(DemoDataTest):
    def test_returns_exactly_n_days_oldest_first(self):
        data = db.review_counts(7, self.book_id)
        self.assertEqual(len(data), 7)
        days = [day for day, _count in data]
        self.assertEqual(days, sorted(days))
        self.assertEqual(days[-1], date.today().isoformat())

    def test_empty_days_are_zero_not_missing(self):
        # 不补零的话，图表会少画几根柱子，看起来像“那天不存在”
        self.assertTrue(all(count == 0 for _day, count in db.review_counts(7, self.book_id)))

    def test_counts_today_reviews(self):
        kp_id = db.due_points(self.book_id, limit=1)[0]["id"]
        db.apply_review(kp_id, 3)
        db.apply_review(kp_id, 3)
        today_counts = db.review_counts(7, self.book_id)[-1][1]
        self.assertEqual(today_counts, 2)

    def test_other_textbook_is_not_counted(self):
        other = db.add_textbook("DS-999", "别的书")
        other_id = db.get_textbook("DS-999")["id"]
        kp_id = db.due_points(self.book_id, limit=1)[0]["id"]
        db.apply_review(kp_id, 3)
        self.assertEqual(db.review_counts(7, other_id)[-1][1], 0)

    def test_old_rows_fall_out_of_the_window(self):
        kp_id = db.due_points(self.book_id, limit=1)[0]["id"]
        old = (date.today() - timedelta(days=10)).isoformat() + " 09:00:00"
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO review (kp_id, grade, quality, interval_days, ease, created_at)"
                " VALUES (?,?,?,?,?,?)", (kp_id, 3, 5, 3, 2.5, old))
        self.assertEqual(db.review_counts(7, self.book_id)[-1][1], 0)
        self.assertEqual(sum(c for _d, c in db.review_counts(30, self.book_id)), 1)


if __name__ == "__main__":
    unittest.main()
