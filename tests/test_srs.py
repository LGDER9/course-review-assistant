# -*- coding: utf-8 -*-
"""srs.py 的用例：间隔推进、失败重置、难度因子上下限、人话描述。"""

import unittest
from datetime import date, timedelta

import _bootstrap  # noqa: F401
import srs


class NextScheduleTest(unittest.TestCase):
    def test_first_pass_is_one_day(self):
        ease, interval, reps, due = srs.next_schedule(2.5, 0, 0, quality=5)
        self.assertEqual(interval, 1)
        self.assertEqual(reps, 1)
        self.assertAlmostEqual(ease, 2.6, places=2)
        self.assertEqual(due, (date.today() + timedelta(days=1)).strftime("%Y-%m-%d"))

    def test_second_pass_is_six_days(self):
        _ease, interval, reps, _due = srs.next_schedule(2.6, 1, 1, quality=5)
        self.assertEqual(interval, 6)
        self.assertEqual(reps, 2)

    def test_interval_sequence_matches_readme(self):
        """连续答对应当得到 1、6、16、45、126 天，README 里写的就是这个序列。"""
        ease, interval, reps = 2.5, 0, 0
        seen = []
        for _ in range(5):
            ease, interval, reps, _due = srs.next_schedule(ease, interval, reps, quality=5)
            seen.append(interval)
        self.assertEqual(seen, [1, 6, 16, 45, 126])

    def test_interval_uses_old_ease(self):
        """间隔用「更新前的」难度因子乘，改顺序会让序列整体偏大，这里锁住行为。"""
        _ease, interval, _reps, _due = srs.next_schedule(2.0, 10, 5, quality=5)
        self.assertEqual(interval, 20)

    def test_failure_resets_interval_and_reps(self):
        ease, interval, reps, due = srs.next_schedule(2.5, 40, 6, quality=2)
        self.assertEqual(interval, 1)
        self.assertEqual(reps, 0)
        self.assertAlmostEqual(ease, 2.18, places=2)
        self.assertEqual(due, (date.today() + timedelta(days=1)).strftime("%Y-%m-%d"))

    def test_ease_has_floor(self):
        ease = 2.5
        for _ in range(6):
            ease, _interval, _reps, _due = srs.next_schedule(ease, 1, 0, quality=2)
        self.assertEqual(ease, srs.MIN_EASE)

    def test_ease_has_ceiling(self):
        ease = 2.5
        for _ in range(6):
            ease, _interval, _reps, _due = srs.next_schedule(ease, 1, 0, quality=5)
        self.assertEqual(ease, srs.MAX_EASE)

    def test_none_values_are_treated_as_fresh(self):
        """db 里老记录可能缺字段，None 不能炸。"""
        ease, interval, reps, _due = srs.next_schedule(None, None, None, quality=5)
        self.assertAlmostEqual(ease, 2.6, places=2)
        self.assertEqual(interval, 1)
        self.assertEqual(reps, 1)


class ApplyTest(unittest.TestCase):
    def test_three_buttons_map_to_quality(self):
        kp = {"ease": 2.5, "interval_days": 10, "reps": 4}
        self.assertEqual(srs.apply(kp, 1)[1], 1)                 # 忘了 → 重置
        self.assertEqual(srs.apply(kp, 2)[2], 5)                 # 模糊 → 通过
        self.assertEqual(srs.apply(kp, 3)[2], 5)                 # 记得 → 通过

    def test_unknown_grade_falls_back_to_five(self):
        kp = {"ease": 2.5, "interval_days": 0, "reps": 0}
        self.assertEqual(srs.apply(kp, 99), srs.next_schedule(2.5, 0, 0, 5))


class DescribeTest(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(srs.describe(0), "明天")
        self.assertEqual(srs.describe(1), "明天")
        self.assertEqual(srs.describe(3), "3 天后")
        self.assertEqual(srs.describe(7), "约 1 周后")
        self.assertEqual(srs.describe(14), "约 2 周后")
        self.assertEqual(srs.describe(30), "约 1 个月后")
        self.assertEqual(srs.describe(365), "约 1.0 年后")


class MasteredTest(unittest.TestCase):
    def test_threshold_is_twenty_one_days(self):
        self.assertFalse(srs.is_mastered({"interval_days": 20}))
        self.assertTrue(srs.is_mastered({"interval_days": 21}))
        self.assertFalse(srs.is_mastered({"interval_days": None}))


if __name__ == "__main__":
    unittest.main()