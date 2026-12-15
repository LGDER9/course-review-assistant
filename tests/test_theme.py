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

    @staticmethod
    def _luminance(color):
        values = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        values = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                  for v in values]
        return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2]

    def _contrast(self, front, back):
        a, b = self._luminance(front), self._luminance(back)
        high, low = max(a, b), min(a, b)
        return (high + 0.05) / (low + 0.05)

    def test_secondary_text_is_readable(self):
        """提示语再淡也不能淡到看不清：正文对比度至少 4.5，页签至少 7。"""
        for name, item in ui_widgets.PALETTES.items():
            self.assertGreaterEqual(self._contrast(item["MUTED"], item["BG"]), 4.5, name)
            self.assertGreaterEqual(self._contrast(item["TAB_INK"], item["BG"]), 7.0, name)
            self.assertGreaterEqual(self._contrast("#ffffff", item["BLUE"]), 4.5, name)
            self.assertGreaterEqual(
                self._contrast(item["HEADER_MUTED"], item["HEADER"]), 4.5, name)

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