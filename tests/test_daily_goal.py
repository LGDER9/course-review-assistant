# -*- coding: utf-8 -*-
"""每日目标：默认取 config，改过之后写进 state.json，重启还在。"""
import json
import tempfile
import unittest
from pathlib import Path

import app_state
import config


class DailyGoalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_file = app_state.STATE_FILE
        self.old_goal = app_state.daily_goal
        app_state.STATE_FILE = Path(self.tmp.name) / "state.json"
        app_state.daily_goal = None

    def tearDown(self):
        app_state.STATE_FILE = self.old_file
        app_state.daily_goal = self.old_goal
        self.tmp.cleanup()

    def test_default_from_config(self):
        self.assertEqual(app_state.get_daily_goal(), config.DAILY_GOAL)

    def test_set_and_persist(self):
        self.assertEqual(app_state.set_daily_goal(35), 35)
        data = json.loads(app_state.STATE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(data["daily_goal"], 35)
        app_state.daily_goal = None
        app_state.load_state()
        self.assertEqual(app_state.get_daily_goal(), 35)

    def test_clamp_and_bad_input(self):
        self.assertEqual(app_state.set_daily_goal(0), app_state.DAILY_GOAL_MIN)
        self.assertEqual(app_state.set_daily_goal(9999), app_state.DAILY_GOAL_MAX)
        before = app_state.get_daily_goal()
        self.assertEqual(app_state.set_daily_goal("abc"), before)
        self.assertEqual(app_state.set_daily_goal(""), before)

    def test_keeps_book_code(self):
        app_state.current_book_code = "DS-001"
        app_state.set_daily_goal(30)
        data = json.loads(app_state.STATE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(data["book_code"], "DS-001")


if __name__ == "__main__":
    unittest.main()