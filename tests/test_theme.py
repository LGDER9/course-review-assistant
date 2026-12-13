# -*- coding: utf-8 -*-
"""配色主题：三套预设、切换后各界面模块常量一起变、选择能存下来。"""
import json
import tempfile
import unittest
from pathlib import Path

import app_state
import gui_tabs
import ui_widgets


class PaletteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_file = app_state.STATE_FILE
        self.old_theme = app_state.theme
        app_state.STATE_FILE = Path(self.tmp.name) / "state.json"
        app_state.theme = None

    def tearDown(self):
        ui_widgets.use_palette("mist")     # 别把别的用例染成暖砂
        app_state.STATE_FILE = self.old_file
        app_state.theme = self.old_theme
        self.tmp.cleanup()

    def test_three_presets(self):
        self.assertEqual(set(ui_widgets.PALETTES), {"mist", "navy", "sand"})
        for item in ui_widgets.PALETTES.values():
            self.assertIn("label", item)
            self.assertIn("HEADER_INK", item)

    def test_switch_updates_every_module(self):
        ui_widgets.use_palette("sand")
        self.assertEqual(gui_tabs.BG, ui_widgets.PALETTES["sand"]["BG"])
        self.assertEqual(gui_tabs.CARD, ui_widgets.PALETTES["sand"]["CARD"])
        self.assertEqual(ui_widgets.current_palette, "sand")

    def test_unknown_falls_back(self):
        ui_widgets.use_palette("不存在")
        self.assertEqual(ui_widgets.current_palette, ui_widgets.DEFAULT_PALETTE)

    def test_theme_persists(self):
        self.assertEqual(app_state.set_theme("navy"), "navy")
        data = json.loads(app_state.STATE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(data["theme"], "navy")
        app_state.theme = None
        app_state.load_state()
        self.assertEqual(app_state.get_theme(), "navy")

    def test_bad_theme_not_saved_as_is(self):
        self.assertEqual(app_state.set_theme("彩虹"), ui_widgets.DEFAULT_PALETTE)


if __name__ == "__main__":
    unittest.main()