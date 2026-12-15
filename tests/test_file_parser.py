# -*- coding: utf-8 -*-
"""file_parser.py 的用例：章节归一、分组键、什么算标题什么不算、PDF 怪字清理。"""

import unittest

import _bootstrap  # noqa: F401
import file_parser as fp


class ChineseNumberTest(unittest.TestCase):
    def test_simple_digits(self):
        self.assertEqual(fp._cn_to_int("3"), 3)
        self.assertEqual(fp._cn_to_int("三"), 3)
        self.assertEqual(fp._cn_to_int("两"), 2)

    def test_teens_and_tens(self):
        self.assertEqual(fp._cn_to_int("十"), 10)
        self.assertEqual(fp._cn_to_int("十一"), 11)
        self.assertEqual(fp._cn_to_int("二十"), 20)

    def test_hundreds(self):
        self.assertEqual(fp._cn_to_int("一百"), 100)
        self.assertEqual(fp._cn_to_int("一百零二"), 102)


class NormalizeChapterTest(unittest.TestCase):
    def test_six_write_styles(self):
        cases = {
            "第三章 线性表": "第3章 线性表",
            "第 3 章  线性表": "第3章 线性表",
            "第三讲 树与二叉树": "第3讲 树与二叉树",
            "Chapter 3 Trees": "第3章 Trees",
            "Part 2 Graphs": "第2部分 Graphs",
            "专题二 综合应用": "专题2 综合应用",
            "【第4章】图": "第4章 图",
        }
        for raw, want in cases.items():
            self.assertEqual(fp.normalize_chapter(raw), want, raw)

    def test_section_number_kept(self):
        self.assertEqual(fp.normalize_chapter("3.1 线性表的定义"), "3.1 线性表的定义")

    def test_date_is_not_touched(self):
        self.assertEqual(fp.normalize_chapter("2019 年 8 月 29 日"), "2019 年 8 月 29 日")

    def test_empty_returns_input(self):
        self.assertEqual(fp.normalize_chapter("   "), "   ")


class ChapterKeyTest(unittest.TestCase):
    def test_same_chapter_same_key(self):
        self.assertEqual(fp.chapter_key("第3章 树"),
                         fp.chapter_key("第三章 树与二叉树"))
        self.assertEqual(fp.chapter_key("第3章 树"), "第3章")

    def test_section_key_keeps_number(self):
        self.assertEqual(fp.chapter_key("3.1 线性表的定义"), "3.1")

    def test_unrecognized_falls_back_to_name(self):
        self.assertEqual(fp.chapter_key("绪论"), "绪论")


class DetectChapterTest(unittest.TestCase):
    def test_normal_heading(self):
        self.assertEqual(fp.detect_chapter("第三章 线性表", "第1章 绪论"), "第3章 线性表")

    def test_long_sentence_with_number_is_not_heading(self):
        line = "3. 栈是只允许在一端插入和删除的线性表"
        self.assertEqual(fp.detect_chapter(line, "第1章 线性表"), "第1章 线性表")

    def test_short_numeric_heading_is_still_heading(self):
        """长度阈值放宽到 12 之后，「3. 栈」这种短标题仍然要认出来。"""
        self.assertEqual(fp.detect_chapter("3. 栈", "第1章 线性表"), "3 栈")

    def test_date_is_not_heading(self):
        self.assertEqual(fp.detect_chapter("2019 年 8 月 29 日", "第1章 绪论"), "第1章 绪论")

    def test_page_number_is_not_heading(self):
        self.assertEqual(fp.detect_chapter("第 3 页", "第1章 绪论"), "第1章 绪论")

    def test_sentence_ending_punctuation_is_not_heading(self):
        self.assertEqual(fp.detect_chapter("第一章 绪论。", "无"), "无")

    def test_viewpoint_with_colon_is_not_heading(self):
        line = "一、决定论的真正问题：它把谁在决定给藏起来了"
        self.assertEqual(fp.detect_chapter(line, "第1章 绪论"), "第1章 绪论")

    def test_bracket_form(self):
        self.assertEqual(fp.detect_chapter("【第4章】图", "第3章 树"), "第4章 图")


class SectionTitleTest(unittest.TestCase):
    def test_section_titles(self):
        self.assertTrue(fp.is_section_title("3.1 栈的定义"))
        self.assertTrue(fp.is_section_title("第 3 节 栈"))

    def test_body_text_is_not_section(self):
        self.assertFalse(fp.is_section_title("3. 栈是只允许在一端插入和删除的线性表"))
        self.assertFalse(fp.is_section_title("3.1 栈是只允许在一端插入和删除的线性表，后进先出。"))
        self.assertFalse(fp.is_section_title(""))


class NormalizeTextTest(unittest.TestCase):
    def test_pdf_ghost_char_after_chapter_number(self):
        """真实 PDF 里出现过「第一章摇 总则」，摇 是空格被错映射出来的。"""
        self.assertEqual(fp._normalize("第一章摇 总则"), "第一章总则")

    def test_cjk_spaces_are_merged(self):
        self.assertEqual(fp._normalize("共 青 团 中 央"), "共青团中央")

    def test_blank_lines_collapsed(self):
        self.assertEqual(fp._normalize("甲\n\n\n\n乙"), "甲\n\n乙")


class CoverageTest(unittest.TestCase):
    TEXT = (
        "（第 1 页）\n"
        "顺序表用一段地址连续的存储单元存放元素，可以按下标随机访问。\n"
        "插入和删除要移动大量元素，时间复杂度是 O(n)。\n"
        "这是线性表最基本的实现方式，几乎所有教材都从这里开始讲。\n"
        "\n"
        "（第 2 页）\n"
        "CHAPTER 02\n"
        "\n"
        "（第 3 页）\n"
        "队列只允许在一端插入、另一端删除，先进先出。\n"
        "循环队列用牺牲一个单元的办法区分队空和队满。\n"
        "队空条件是 front == rear，队满条件是 (rear+1)%MAXSIZE == front。\n"
        "假溢出是顺序队列最常见的问题，解决办法就是把数组看成首尾相接的环。\n"
    )

    def test_all_pages_covered(self):
        points = [("第1章 线性表", "顺序表用一段地址连续的存储单元存放元素", 1),
                  ("第3章 队列", "队列只允许在一端插入、另一端删除", 3)]
        report = fp.page_coverage(self.TEXT, points)
        self.assertEqual(report["pages"], 3)
        self.assertEqual(report["lost"], [])

    def test_missing_page_is_reported(self):
        points = [("第1章 线性表", "顺序表用一段地址连续的存储单元存放元素", 1)]
        report = fp.page_coverage(self.TEXT, points)
        self.assertEqual(report["lost"], [3])

    def test_cover_page_is_not_reported_as_lost(self):
        """封面只有一行字，属于「过渡页」，不能和「整页正文丢了」一起报警。"""
        points = [("第1章 线性表", "顺序表用一段地址连续的存储单元存放元素", 1),
                  ("第3章 队列", "队列只允许在一端插入、另一端删除", 3)]
        report = fp.page_coverage(self.TEXT, points)
        self.assertIn(2, report["short"])
        self.assertEqual(report["lost"], [])

    def test_plain_text_has_no_pages(self):
        report = fp.page_coverage("没有页码标记的一整段文字", [("第1章", "文字", 1)])
        self.assertEqual(report["pages"], 0)


class JunkChapterTest(unittest.TestCase):
    """代码课件里被误认成章节的代码行，界面上不该出现在章节下拉框里。"""

    def test_code_lines_are_junk(self):
        for name in ("3 + 4j", "19 67208814672", "1 st_student", "x = y + 1", "3 字典"):
            self.assertTrue(fp.is_junk_chapter(name), name)

    def test_real_chapters_kept(self):
        for name in ("第3章 Python语言基础", "第三章 线性表", "专题二 综合应用",
                     "Chapter 3 Trees", "未分章", ""):
            self.assertFalse(fp.is_junk_chapter(name), name)

    def test_chapter_with_code_word_kept(self):
        # 带「第X章」的一律不动，哪怕标题里有下划线或运算符
        self.assertFalse(fp.is_junk_chapter("第2章 bool_ops 与 a+b"))


if __name__ == "__main__":
    unittest.main()