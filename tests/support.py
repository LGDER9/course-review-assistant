# -*- coding: utf-8 -*-
"""
support.py —— 用例共用的夹具

数据库是模块级全局路径（db.DB_PATH），所以每个用例都换到自己的临时目录，
绝不碰 data/review.db：跑测试不该动用户真实数据。
"""

import shutil
import tempfile
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401  确保能找到上层模块
import db


class TempDBTest(unittest.TestCase):
    """每个用例一个全新的空库，结束就删掉。"""

    def setUp(self):
        self._old_path = db.DB_PATH
        self.tmpdir = Path(tempfile.mkdtemp(prefix="review_test_"))
        db.DB_PATH = self.tmpdir / "test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self._old_path
        shutil.rmtree(self.tmpdir, ignore_errors=True)


class DemoDataTest(TempDBTest):
    """在临时库里导入演示教材，供需要真实数据的用例使用。"""

    def setUp(self):
        super().setUp()
        import demo_data

        demo_data.load_demo(force=True)
        self.book = db.get_textbook(demo_data.BOOK_CODE)
        self.assertIsNotNone(self.book, "演示数据没导入成功")
        self.book_id = self.book["id"]