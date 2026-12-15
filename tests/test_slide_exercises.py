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

    def test_hyphen_number_and_code_answer(self):
        """例2-9 这种带连字符的题号要认，代码行就是答案。"""
        entries = slide_exercises.find_exercises(
            [(10, ["例2-9: 输入三位整数，输出逆序数。",
                    "n = int(input())", "print(n)"])])
        entry = entries[0]
        self.assertEqual(entry["label"], "例2-9")
        self.assertEqual(entry["question"], "输入三位整数，输出逆序数。")
        self.assertIn("print(n)", entry["answer"])
        self.assertTrue(entry["has_answer"])

    def test_cross_page_example_merged(self):
        """题干和分析在第 20 页、代码在第 21 页，要并成一道。"""
        entries = slide_exercises.find_exercises([
            (20, ["例2-9: 输入三位整数，输出逆序数。", "例如 n=127。",
                  "分析：分三步。", "输入 n。"]),
            (21, ["例2-9: 输入三位整数，输出逆序数。", "例如 n=127。",
                  "n = int(input())", "print(n)"]),
        ])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["page"], 20)
        self.assertIn("分三步", entries[0]["answer"])
        self.assertIn("print(n)", entries[0]["answer"])

    def test_bugfix_code_stays_in_question(self):
        """改错题：有错的代码属于题干，「# 修正：」后面才是答案。"""
        entries = slide_exercises.find_exercises([
            (30, ["课堂练习", "改正程序中的错误，并写出输出",
                  'print("x=%d" % 3.14)', "# 修正：",
                  'print("x=%.2f" % 3.14)']),
        ])
        entry = entries[0]
        self.assertIn('print("x=%d" % 3.14)', entry["question"])
        self.assertIn('print("x=%.2f" % 3.14)', entry["answer"])
        self.assertTrue(entry["has_answer"])

    def test_code_with_placeholder_stays_in_question(self):
        """填空练习里的代码骨架不是答案。"""
        entries = slide_exercises.find_exercises([
            (50, ["练习", "交换 a、b", "a = 100", "b = 200",
                  "#这里添加你的代码", "print(a)", "print(b)"]),
        ])
        self.assertFalse(entries[0]["has_answer"])
        self.assertIn("#这里添加你的代码", entries[0]["question"])

    def test_table_rows_dropped_and_fstring_question_expanded(self):
        entries = slide_exercises.find_exercises([
            (60, ["练习", "使用f-string输出", "答案：", "x = 2026",
                  'accuracy = 0.9524', "写法 | 含义 | 示例",
                  '{x} | 默认输出 | f"{x}"', 'print(f"{x}")']),
        ])
        entry = entries[0]
        self.assertNotIn("|", entry["answer"])
        self.assertIn("x", entry["question"])
        self.assertIn("accuracy", entry["question"])


class ImportTest(support.TempDBTest):
    def setUp(self):
        super().setUp()
        db.add_textbook("T-9", "课件教材")
        self.book = db.get_textbook("T-9")
        db.add_knowledge(self.book["id"], "第1章 绪论", "数组是连续存储的线性表。", page_no=2)
        db.add_knowledge(self.book["id"], "第2章 线性表", "顺序表支持随机访问。", page_no=4)

    def test_chapter_follows_file_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._make_pptx(Path(tmp))
            result = slide_exercises.import_from_pptx(self.book["id"], path, 1, 3)
        self.assertEqual(result["chapter"], "例题")
        questions = db.list_exercises(self.book["id"])
        self.assertEqual(len(questions), 3)
        self.assertEqual({row["chapter"] for row in questions}, {"例题"})

    def test_skips_no_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._make_pptx(Path(tmp))
            result = slide_exercises.import_from_pptx(self.book["id"], path, 1, 3)
        self.assertEqual(result["added"], 3)
        self.assertEqual(result["no_answer"], 1)

    def test_duplicate_not_imported_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._make_pptx(Path(tmp))
            first = slide_exercises.import_from_pptx(self.book["id"], path, 1, 3)
            second = slide_exercises.import_from_pptx(self.book["id"], path, 1, 3)
        self.assertEqual(first["added"], 3)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["duplicate"], 3)
        self.assertEqual(len(db.list_exercises(self.book["id"])), 3)

    def test_reextract_repairs_wrong_chapter(self):
        """以前抽乱的章节（「3 + 4j」那种），再抽一次就改回文件名，且不重复入库。"""
        db.add_exercise(self.book["id"], "求数组 a[n] 中最大元素的比较次数。",
                        "n-1 次", chapter="3 + 4j", qtype="简答")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._make_pptx(Path(tmp))
            result = slide_exercises.import_from_pptx(self.book["id"], path, 1, 3)
        self.assertEqual(result["chapter_fixed"], 1)
        rows = [row for row in db.list_exercises(self.book["id"])
                if "最大元素的比较次数" in row["question"]]
        self.assertEqual(rows[0]["chapter"], "例题")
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


class ImageTest(support.TempDBTest):
    """物理题离不开图：嵌入的图片要抽出来，抽不到就靠整页导出（这里只测嵌图路径）。"""

    def setUp(self):
        super().setUp()
        db.add_textbook("PH-1", "大学物理")
        self.book = db.get_textbook("PH-1")

    def test_embedded_picture_attached(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._physics_pptx(Path(tmp), with_picture=True)
            result = slide_exercises.import_from_pptx(
                self.book["id"], path, 1, 3, render_images=False)
            row = db.list_exercises(self.book["id"])[0]
            saved = Path(db.DB_PATH).parent / row["image"]
            self.assertTrue(saved.exists())
        self.assertEqual(result["with_image"], 1)
        self.assertTrue(row["image"].startswith("images/"))

    def test_no_picture_no_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._physics_pptx(Path(tmp), with_picture=False)
            result = slide_exercises.import_from_pptx(
                self.book["id"], path, 1, 3, render_images=False)
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["with_image"], 0)
        self.assertEqual(db.list_exercises(self.book["id"])[0]["image"], "")

    def test_duplicate_backfills_missing_image(self):
        db.add_exercise(self.book["id"], "如图，求物块沿斜面下滑的加速度。",
                        "a=g sinθ", chapter="物理例题")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._physics_pptx(Path(tmp), with_picture=True)
            result = slide_exercises.import_from_pptx(
                self.book["id"], path, 1, 3, render_images=False)
        row = db.list_exercises(self.book["id"])[0]
        self.assertEqual(result["added"], 0)
        self.assertTrue(row["image"])
        self.assertEqual(len(db.list_exercises(self.book["id"])), 1)

    def _physics_pptx(self, folder, with_picture=True):
        from PIL import Image, ImageDraw
        from pptx import Presentation
        from pptx.util import Inches

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(0.4), Inches(0.2), Inches(9), Inches(1.2))
        box.text_frame.text = "例1：如图，求物块沿斜面下滑的加速度。\n解：a=g sinθ"
        if with_picture:
            fig = folder / "fig.png"
            image = Image.new("RGB", (320, 180), "white")
            ImageDraw.Draw(image).rectangle([20, 20, 300, 160], outline="black", width=4)
            image.save(fig)
            slide.shapes.add_picture(str(fig), Inches(1), Inches(1.6), width=Inches(3))
        path = folder / "物理例题.pptx"
        prs.save(str(path))
        return path


if __name__ == "__main__":
    unittest.main()