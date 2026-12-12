# -*- coding: utf-8 -*-
"""界面取字段的小工具：题库返回 sqlite3.Row，挖空题返回 dict，两种都要取得到。"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import db
import demo_data
import gui_tabs


class RowGetTest(unittest.TestCase):
    def test_dict(self):
        self.assertEqual(gui_tabs._row_get({"page": 3}, "page"), 3)
        self.assertIsNone(gui_tabs._row_get({}, "page"))

    def test_sqlite_row(self):
        """Row 没有 .get()，之前直接 .get 会让自测一点开就崩。"""
        with tempfile.TemporaryDirectory() as tmp:
            old = db.DB_PATH
            db.DB_PATH = Path(tmp) / "t.db"
            try:
                db.init_db()
                demo_data.load_demo(force=True)
                book = db.list_textbooks()[0]
                row = db.list_exercises(book["id"])[0]
                self.assertIsInstance(row, sqlite3.Row)
                self.assertIsNone(gui_tabs._row_get(row, "page"))
                self.assertEqual(gui_tabs._row_get(row, "qtype"), row["qtype"])
                self.assertIsNone(gui_tabs._row_get(row, "不存在的字段"))
            finally:
                db.DB_PATH = old


if __name__ == "__main__":
    unittest.main()