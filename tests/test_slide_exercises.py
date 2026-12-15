# -*- coding: utf-8 -*-
"""PPT 例题抽取：只认带题号且有答案的块，按页范围入库，重复的不再进。"""

import tempfile
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
import db
import slide_exercises
import support


def _slides():
    return [
        (3, ["例1：求数组 a[n] 中最大元素的比较次数。",
             "解：需要 n-1 次比较，所以时间复杂度 O(n)。"]),
        (4, ["练习 2 顺序表和链表哪个支持随机访问？",
             "答：顺序表，下标访问 O(1)。",
             "例2 若 f(n)=3n^2+2n，求时间复杂度。"]),
        (5, ["例 3", "设栈的入栈序列是 1 2 3，写出所有可能的出栈序列。", "解析：共有 5 种。"]),
        (6, ["例如：数组就是一段连续空间。",
             "课后作业 1 画图说明链表的插入过程。"]),
    ]


class FindTest(unittest.TestCase):
    def setUp(self):
        self.entries = slide_exercises.find_exercises(_slides())
        self.texts = [e["question"] for e in self.entries]

    def test_count_and_pages(self):
        self.assertEqual([e["page"] for e in self.entries], [3, 4, 4, 5, 6])

    def test_marker_stripped(self):
        self.assertEqual(self.entries[0]["question"], "求数组 a[n] 中最大元素的比较次数。")
        self.assertEqual(self.entries[0]["label"], "例1")

    def test_answer_boundaries(self):
        self.assertEqual(self.entries[0]["answer"], "需要 n-1 次比较，所以时间复杂度 O(n)。")
        # 第 4 页的例2 后面没有解，答案必须是空的，不能把下一题的内容或页脚吞进来
        self.assertFalse(self.entries[2]["has_answer"])
        self.assertEqual(self.entries[2]["answer"], "")

    def test_analysis_marker_not_cut_to_shorter_word(self):
        """「解析：」不能被当成「解」+「析：…」。"""
        self.assertEqual(self.entries[3]["answer"], "共有 5 种。")

    def test_example_word_is_not_a_question(self):
        self.assertFalse(any("例如" in text for text in self.texts))

    def test_title_only_marker(self):
        self.assertTrue(self.entries[3]["question"].startswith("设栈的入栈序列"))

    def test_qtype(self):
        self.assertEqual(self.entries[0]["qtype"], "计算")
        self.assertEqual(self.entries[3]["qtype"], "简答")

    def test_inline_answer(self):
        entries = slide_exercises.find_exercises([(7, ["例4 求 x。解：x=2"])])
        self.assertEqual(entries[0]["question"], "求 x")
        self.assertEqual(entries[0]["answer"], "x=2")

    def test_choice_options(self):
        entries = slide_exercises.find_exercises(
            [(8, ["例5 下面哪个是线性结构？", "A．树 B．图 C．栈 D．堆", "答：C"])])
        self.assertEqual(entries[0]["qtype"], "选择")
        self.assertIn("A．树", entries[0]["options"])

    def test_fill_blank(self):
        entries = slide_exercises.find_exercises(
            [(9, ["练习1 栈的插入在______进行。", "答：栈顶"])])
        self.assertEqual(entries[0]["qtype"], "填空")


class ChapterTest(unittest.TestCase):
    def test_nearest_page(self):
        rows = [{"page_no": 2, "chapter": "第1章 绪论"},
                {"page_no": 5, "chapter": "第2章 线性表"},
                {"page_no": 9, "chapter": "第3章 栈"}]
        self.assertEqual(slide_exercises.chapter_for_page(rows, 6), "第2章 线性表")
        self.assertEqual(slide_exercises.chapter_for_page(rows, 20), "第3章 栈")
        self.assertEqual(slide_exercises.chapter_for_page(rows, 1), "")


class ImportTest(support.TempDBTest):
    def setUp(self):
        super().setUp()
        db.add_textbook("T-9", "课件教材")
        self.book = db.get_textbook("T-9")
        db.add_knowledge(self.book["id"], "第1章 绪论", "数组是连续存储的线性表。", page_no=2)
        db.add_knowledge(self.book["id"], "第2章 线性表", "顺序表支持随机访问。", page_no=4)

    def test_import_skips_no_answer_and_assigns_chapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows, _hint = slide_exercises.read_slides(self._make_pptx(Path(tmp)), 1, 3)
            # 直接复用 find + 入库逻辑，避免依赖真实文件里的版式
            entries = slide_exercises.find_exercises(rows)
            self.assertTrue(entries)
            result = self._import_entries(entries)
        self.assertEqual(result["added"], 3)
        self.assertEqual(result["no_answer"], 1)
        questions = db.list_exercises(self.book["id"])
        self.assertEqual(len(questions), 3)
        chapters = {row["chapter"] for row in questions}
        # 第 1 页前面没有知识点，定位不到章节；第 2、3 页归到最近的「第1章」
        self.assertEqual(chapters, {"", "第1章 绪论"})

    def test_duplicate_not_imported_twice(self):
        entries = slide_exercises.find_exercises(_slides())
        first = self._import_entries(entries)
        second = self._import_entries(entries)
        # 第 4 页的例2、第 6 页的课后作业都没写答案，不入库
        self.assertEqual(first["added"], 3)
        self.assertEqual(first["no_answer"], 2)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["duplicate"], 3)
        self.assertEqual(len(db.list_exercises(self.book["id"])), 3)

    def test_import_from_pptx_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._make_pptx(Path(tmp))
            result = slide_exercises.import_from_pptx(self.book["id"], path, 2, 3)
        self.assertEqual(result["pages"], 2)
        self.assertEqual(result["found"], 3)
        self.assertEqual(result["added"], 2)     # 第 3 页的例2 没答案
        self.assertEqual(result["no_answer"], 1)
        row = db.list_exercises(self.book["id"])[0]
        self.assertIn("PPT 第 2 页", row["explanation"])

    # ------------------------------------------------
    def _import_entries(self, entries):
        rows = db.list_knowledge(self.book["id"])
        existing = {slide_exercises._norm(row["question"])
                    for row in db.list_exercises(self.book["id"])}
        result = {"added": 0, "duplicate": 0, "no_answer": 0,
                  "found": len(entries), "examples": []}
        for entry in entries:
            if not entry["has_answer"] or not entry["question"]:
                result["no_answer"] += 1
                continue
            key = slide_exercises._norm(entry["question"])
            if key in existing:
                result["duplicate"] += 1
                continue
            db.add_exercise(self.book["id"], entry["question"], entry["answer"],
                            chapter=slide_exercises.chapter_for_page(rows, entry["page"]),
                            qtype=entry["qtype"], options=entry["options"])
            existing.add(key)
            result["added"] += 1
        return result

    def _make_pptx(self, folder):
        from pptx import Presentation
        from pptx.util import Inches

        prs = Presentation()
        for lines in (_slides()[0][1], _slides()[1][1], _slides()[2][1]):
            slide = prs.slides.add_slide(prs.slide_layouts[6])
            box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(8), Inches(4))
            box.text_frame.text = "\n".join(lines)
        path = folder / "例题.pptx"
        prs.save(str(path))
        return path


if __name__ == "__main__":
    unittest.main()