# -*- coding: utf-8 -*-
"""窗口位置记忆：关窗写进 state.json，下次打开收进屏幕内再用。"""
import json
import tempfile
import unittest
from pathlib import Path

import app_state
from gui import clamp_geometry, pick_book_index


class WindowStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_file = app_state.STATE_FILE
        self.old_window = app_state.window
        app_state.STATE_FILE = Path(self.tmp.name) / "state.json"
        app_state.window = None

    def tearDown(self):
        app_state.STATE_FILE = self.old_file
        app_state.window = self.old_window
        self.tmp.cleanup()

    def test_set_and_reload(self):
        app_state.set_window("1180x800+120+80")
        data = json.loads(app_state.STATE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(data["window"], "1180x800+120+80")
        app_state.window = None
        app_state.load_state()
        self.assertEqual(app_state.get_window(), "1180x800+120+80")

    def test_empty_ignored(self):
        app_state.set_window("")
        self.assertIsNone(app_state.get_window())
        self.assertFalse(app_state.STATE_FILE.exists())

    def test_remembered_book_is_selected(self):
        books = [{"book_code": "DS-001"}, {"book_code": "001"}]
        self.assertEqual(pick_book_index(books, "001"), 1)
        self.assertEqual(pick_book_index(books, "DS-001"), 0)
        self.assertEqual(pick_book_index(books, "已经删了"), 0)
        self.assertEqual(pick_book_index([], "001"), 0)
        # 没存过偏好时落在最近新建的那本，而不是永远第一本
        self.assertEqual(pick_book_index(books, None), 1)

    def test_book_choice_persists(self):
        old = app_state.current_book_code
        app_state.current_book_code = None
        app_state.switch_book("001")
        app_state.current_book_code = None
        app_state.load_state()
        self.assertEqual(app_state.current_book_code, "001")
        app_state.current_book_code = old
        app_state.save_state()

    def test_clamp_inside_screen(self):
        self.assertEqual(clamp_geometry("1180x800+120+80", 2560, 1600),
                         "1180x800+120+80")

    def test_clamp_off_screen(self):
        # 换显示器 / 拔掉外接屏之后，别把窗口恢复到看不见的地方
        self.assertEqual(clamp_geometry("1180x800+3000+1500", 1920, 1080),
                         "1180x800+740+280")

    def test_clamp_too_large(self):
        self.assertEqual(clamp_geometry("4000x3000+0+0", 1920, 1080),
                         "1880x1020+0+0")

    def test_clamp_bad_format(self):
        self.assertIsNone(clamp_geometry("", 1920, 1080))
        self.assertIsNone(clamp_geometry("zoomed", 1920, 1080))


if __name__ == "__main__":
    unittest.main()