# -*- coding: utf-8 -*-
"""
test_docx_streak.py —— Word 导入与连续打卡

Word 这里刻意不装 python-docx：.docx 就是个 zip，正文在 word/document.xml，
用标准库读反而更稳（少一个依赖，交作业时 clone 下来就能跑）。
连续打卡最容易错在"今天还没学就判定断签"，所以边界都按天写清楚。
"""

import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path

import _bootstrap  # noqa: F401
import db
import file_parser
from support import DemoDataTest, TempDBTest

DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>第一章 线性表</w:t></w:r></w:p>
    <w:p><w:r><w:t>顺序表是用一段地址连续的存储单元依次存放线性表的数据元素。</w:t></w:r></w:p>
    <w:p><w:r><w:t>链表通过指针把在内存中不必连续的结点连接起来。</w:t></w:r></w:p>
  </w:body>
</w:document>
"""


class DocxTest(unittest.TestCase):
    def _make_docx(self, xml=DOC_XML):
        tmp = Path(tempfile.mkdtemp(prefix="docx_test_")) / "讲义.docx"
        with zipfile.ZipFile(tmp, "w") as package:
            package.writestr("word/document.xml", xml)
            package.writestr("[Content_Types].xml", "<Types/>")
        return tmp

    def test_extracts_paragraphs(self):
        text, message = file_parser.extract_any(self._make_docx())
        self.assertIn("顺序表", text)
        self.assertIn("链表", text)
        self.assertIn("成功提取", message)

    def test_heading_kept_as_own_line(self):
        text, _ = file_parser.extract_any(self._make_docx())
        self.assertIn("第一章 线性表", text)

    def test_paragraphs_are_separated_by_blank_line(self):
        # 切分知识点按空行分段；只用单换行的话整篇 Word 会变成一条知识点
        text, _ = file_parser.extract_any(self._make_docx())
        self.assertIn("数据元素。\n\n链表", text)

    def test_splits_into_multiple_points_with_chapter(self):
        text, _ = file_parser.extract_any(self._make_docx())
        points = file_parser.split_points(text)
        self.assertGreaterEqual(len(points), 2)
        self.assertEqual(points[0][0], "第1章 线性表")

    def test_missing_document_xml_is_reported(self):
        tmp = Path(tempfile.mkdtemp(prefix="docx_bad_")) / "坏文件.docx"
        with zipfile.ZipFile(tmp, "w") as package:
            package.writestr("hello.txt", "not a docx")
        text, message = file_parser.extract_any(tmp)
        self.assertEqual(text, "")
        self.assertIn("不是有效的 Word", message)

    def test_suffix_is_supported(self):
        self.assertIn(".docx", file_parser.DOCX_SUFFIXES)

    def test_missing_document_xml_is_reported(self):
        tmp = Path(tempfile.mkdtemp(prefix="docx_bad_")) / "坏文件.docx"
        with zipfile.ZipFile(tmp, "w") as package:
            package.writestr("hello.txt", "not a docx")
        text, message = file_parser.extract_any(tmp)
        self.assertEqual(text, "")
        self.assertIn("不是有效的 Word", message)

    def test_suffix_is_supported(self):
        self.assertIn(".docx", file_parser.DOCX_SUFFIXES)

    def test_chinese_heading_style_id_is_resolved(self):
        # 中文版 Word 里「标题 1」的样式 id 常常就是 "1"，得靠 styles.xml 认
        xml = DOC_XML.replace('<w:pStyle w:val="Heading1"/>', '<w:pStyle w:val="1"/>')
        styles = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:styleId="1"><w:name w:val="heading 1"/></w:style>
  <w:style w:styleId="a"><w:name w:val="Normal"/></w:style>
</w:styles>"""
        tmp = Path(tempfile.mkdtemp(prefix="docx_style_")) / "中文讲义.docx"
        with zipfile.ZipFile(tmp, "w") as package:
            package.writestr("word/document.xml", xml)
            package.writestr("word/styles.xml", styles)
        text, _ = file_parser.extract_any(tmp)
        # 标题前后有空行，正文才不会被粘到章节名后面
        self.assertIn("第一章 线性表\n\n顺序表", text)



class DocxImportTest(DemoDataTest):
    def test_saved_points_land_in_the_right_chapter(self):
        import flows
        tmp = Path(tempfile.mkdtemp(prefix="docx_import_")) / "讲义.docx"
        with zipfile.ZipFile(tmp, "w") as package:
            package.writestr("word/document.xml", DOC_XML)
        text, _ = file_parser.extract_any(tmp)
        points = file_parser.split_points(text)
        count, skipped = flows._save_points(self.book, points, "讲义.docx")
        self.assertGreaterEqual(count, 2)
        chapters = {row["chapter"] for row in db.list_knowledge(self.book_id)}
        self.assertIn("第1章 线性表", chapters)


class StreakTest(DemoDataTest):
    def _insert(self, day, count=1):
        kp_id = db.due_points(self.book_id, limit=1)[0]["id"]
        with db.get_conn() as conn:
            for index in range(count):
                conn.execute(
                    "INSERT INTO review (kp_id, grade, quality, interval_days, ease, created_at)"
                    " VALUES (?,?,?,?,?,?)",
                    (kp_id, 3, 5, 3, 2.5, f"{day} 20:0{index}:00"))

    def test_no_reviews_is_zero(self):
        self.assertEqual(db.streak(self.book_id), 0)

    def test_today_only_is_one(self):
        self._insert(date.today().isoformat())
        self.assertEqual(db.streak(self.book_id), 1)

    def test_today_and_yesterday_is_two(self):
        self._insert(date.today().isoformat())
        self._insert((date.today() - timedelta(days=1)).isoformat())
        self.assertEqual(db.streak(self.book_id), 2)

    def test_yesterday_only_still_counts(self):
        # 今天还没开始学，不能显示成 0 天把人劝退
        self._insert((date.today() - timedelta(days=1)).isoformat())
        self.assertEqual(db.streak(self.book_id), 1)

    def test_gap_breaks_the_streak(self):
        self._insert(date.today().isoformat())
        self._insert((date.today() - timedelta(days=3)).isoformat())
        self.assertEqual(db.streak(self.book_id), 1)

    def test_old_streak_without_today_is_zero(self):
        self._insert((date.today() - timedelta(days=5)).isoformat())
        self.assertEqual(db.streak(self.book_id), 0)


if __name__ == "__main__":
    unittest.main()