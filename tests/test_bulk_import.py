# -*- coding: utf-8 -*-
"""
test_bulk_import.py —— 批量导入题库

表格是用户手写的，错法五花八门：少写答案、题型写错、选择题没写选项、
Excel 存成 GBK、从 Excel 复制出来是制表符。这里把能想到的都钉一遍。
"""

import tempfile
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
import bulk_import

CSV_TEXT = """章节,题型,题干,选项,答案,解析
第1章 线性表,计算,首地址 1000、每元素 4 字节，第 6 个元素地址,,"1000+(6-1)*4",按公式算
第2章 栈与队列,填空,栈的插入和删除都在______进行,,栈顶,后进先出
"""


class ParseTest(unittest.TestCase):
    def test_basic(self):
        items, errors = bulk_import.parse(CSV_TEXT)
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["qtype"], "计算")
        self.assertEqual(items[0]["answer"], "1000+(6-1)*4")
        self.assertEqual(items[0]["chapter"], "第1章 线性表")
        self.assertEqual(items[1]["answer"], "栈顶")

    def test_default_qtype(self):
        text = "题干,答案\n栈的特点是什么,后进先出\n"
        items, errors = bulk_import.parse(text)
        self.assertEqual(errors, [])
        self.assertEqual(items[0]["qtype"], "简答")

    def test_tab_separated(self):
        text = "章节\t题型\t题干\t答案\n第1章\t填空\t栈顶在哪\t栈顶\n"
        items, errors = bulk_import.parse(text)
        self.assertEqual(errors, [])
        self.assertEqual(items[0]["question"], "栈顶在哪")

    def test_missing_header(self):
        items, errors = bulk_import.parse("第1章,计算,题目,答案\n")
        self.assertEqual(items, [])
        self.assertTrue(errors)
        self.assertIn("表头", errors[0][1])

    def test_missing_answer(self):
        text = "章节,题型,题干,答案\n第1章,计算,求值,\n"
        items, errors = bulk_import.parse(text)
        self.assertEqual(items, [])
        self.assertEqual(errors[0][0], 2)
        self.assertIn("答案", errors[0][1])

    def test_unknown_qtype(self):
        text = "章节,题型,题干,答案\n第1章,论述题,说说看,随便\n"
        items, errors = bulk_import.parse(text)
        self.assertEqual(items, [])
        self.assertIn("题型", errors[0][1])

    def test_choice_needs_options(self):
        text = "章节,题型,题干,选项,答案\n第1章,选择,哪个是栈的特点,,后进先出\n"
        items, errors = bulk_import.parse(text)
        self.assertEqual(items, [])
        self.assertIn("选项", errors[0][1])

    def test_blank_lines_ignored(self):
        text = "章节,题型,题干,答案\n\n第1章,填空,栈顶在哪,栈顶\n\n"
        items, errors = bulk_import.parse(text)
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)

    def test_empty_file(self):
        items, errors = bulk_import.parse("   ")
        self.assertEqual(items, [])
        self.assertTrue(errors)


class FileTest(unittest.TestCase):
    def test_gbk_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "题库.csv"
            path.write_bytes(CSV_TEXT.encode("gbk"))
            items, errors = bulk_import.parse_file(path)
            self.assertEqual(errors, [])
            self.assertEqual(len(items), 2)

    def test_bom_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "题库.csv"
            path.write_text(CSV_TEXT, encoding="utf-8-sig")
            items, errors = bulk_import.parse_file(path)
            self.assertEqual(errors, [])
            self.assertEqual(len(items), 2)


class TemplateTest(unittest.TestCase):
    def test_template_can_be_parsed_back(self):
        """模板发给用户，用户填完导回来，格式必须能被自己读懂。"""
        items, errors = bulk_import.parse(bulk_import.template_csv())
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(items), 2)
        self.assertIn("计算", {item["qtype"] for item in items})