# -*- coding: utf-8 -*-
"""db.py 与 export.py 的用例：增删改查、复习进度、章节合并、备份恢复、Anki 文本。

这几个动作都会写真实数据，所以全部在临时库里跑，跑完删掉。
"""

import json
import unittest

import _bootstrap  # noqa: F401
import db
import export
import support


class KnowledgeCRUDTest(support.TempDBTest):
    def setUp(self):
        super().setUp()
        db.add_textbook("T-1", "测试教材")
        self.book = db.get_textbook("T-1")
        db.add_knowledge(self.book["id"], "第1章 绪论", "线性表是最常用的数据结构。", page_no=3)

    def test_add_and_list(self):
        rows = db.list_knowledge(self.book["id"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["page_no"], 3)

    def test_duplicate_content_is_deduped(self):
        """同一段文字重复导入会产生两条，dedupe_knowledge 负责收掉多余的那条，这是之前修过的 bug。"""
        db.add_knowledge(self.book["id"], "第1章 绪论", "线性表是最常用的数据结构。", page_no=3)
        self.assertEqual(len(db.list_knowledge(self.book["id"])), 2)
        removed = db.dedupe_knowledge(self.book["id"])
        self.assertEqual(removed, 1)
        self.assertEqual(len(db.list_knowledge(self.book["id"])), 1)

    def test_update_knowledge(self):
        row = db.list_knowledge(self.book["id"])[0]
        db.update_knowledge(row["id"], chapter="第2章 栈", content="改过的正文", is_key=1)
        changed = db.get_knowledge(row["id"])
        self.assertEqual(changed["chapter"], "第2章 栈")
        self.assertEqual(changed["content"], "改过的正文")
        self.assertEqual(changed["is_key"], 1)

    def test_review_pushes_due_date(self):
        row = db.list_knowledge(self.book["id"])[0]
        db.apply_review(row["id"], 3)
        after = db.get_knowledge(row["id"])
        self.assertEqual(after["reps"], 1)
        self.assertGreaterEqual(after["interval_days"], 1)


class MergeChaptersTest(support.TempDBTest):
    def test_merge_moves_points_and_exercises(self):
        db.add_textbook("T-2", "测试教材")
        book = db.get_textbook("T-2")
        db.add_knowledge(book["id"], "第3章 树", "树是非线性结构。")
        db.add_knowledge(book["id"], "第三章 树与二叉树", "二叉树每个结点至多两棵子树。")
        db.add_exercise(book["id"], "树的定义？", "树是非线性结构。", chapter="第三章 树与二叉树")

        db.merge_chapters(book["id"], ["第3章 树", "第三章 树与二叉树"], "第3章 树与二叉树")

        chapters = {row["chapter"] for row in db.list_knowledge(book["id"])}
        self.assertEqual(chapters, {"第3章 树与二叉树"})
        self.assertEqual(db.list_exercises(book["id"])[0]["chapter"], "第3章 树与二叉树")

    def test_same_chapter_same_key(self):
        import file_parser

        self.assertEqual(file_parser.chapter_key("第3章 树"),
                         file_parser.chapter_key("第三章 树与二叉树"))


class BackupRestoreTest(support.DemoDataTest):
    def test_backup_writes_five_tables(self):
        path, counts = export.write_backup(self.tmpdir / "backup.json")
        self.assertTrue(path.exists())
        for table in ("textbook", "knowledge_point", "exercise"):
            self.assertIn(table, counts)
            self.assertGreater(counts[table], 0)
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["format"], export.FORMAT_VERSION)

    def test_restore_keeps_progress(self):
        row = db.list_knowledge(self.book_id)[0]
        db.apply_review(row["id"], 3)
        before = db.get_knowledge(row["id"])

        path, _counts = export.write_backup(self.tmpdir / "backup.json")
        restored = export.restore(path)
        self.assertEqual(len(restored), 1)

        new_code = restored[0][0]
        self.assertNotEqual(new_code, "DS-001")      # 冲突时加副本后缀
        self.assertTrue(new_code.startswith("DS-001-副本"))

        new_book = db.get_textbook(new_code)
        copied = [item for item in db.list_knowledge(new_book["id"])
                  if item["content"] == before["content"]]
        self.assertTrue(copied)
        self.assertEqual(copied[0]["interval_days"], before["interval_days"])

    def test_restore_after_delete_keeps_original_code(self):
        path, _counts = export.write_backup(self.tmpdir / "backup.json")
        db.delete_textbook("DS-001")
        restored = export.restore(path)
        self.assertEqual(restored[0][0], "DS-001")

    def test_bad_file_is_rejected(self):
        bad = self.tmpdir / "bad.json"
        bad.write_text('{"hello": 1}', encoding="utf-8")
        with self.assertRaises(ValueError):
            export.read_backup(bad)


class AnkiExportTest(support.DemoDataTest):
    def test_header_and_count(self):
        text, count = export.anki_text(self.book_id)
        self.assertGreater(count, 0)
        lines = text.strip().splitlines()
        self.assertEqual(lines[0], "#separator:tab")
        self.assertEqual(lines[1], "#html:true")
        self.assertEqual(lines[2], "#deck:课程复习")
        self.assertEqual(len(lines), count + 3)

    def test_every_line_has_three_fields(self):
        text, count = export.anki_text(self.book_id)
        for line in text.strip().splitlines()[3:]:
            self.assertEqual(len(line.split("\t")), 3)
            self.assertNotIn("\n", line)

    def test_key_points_are_tagged(self):
        text, _count = export.anki_text(self.book_id)
        self.assertIn("重点", text)

    def test_write_anki_file(self):
        path, count = export.write_anki(self.tmpdir / "cards.txt", self.book_id)
        self.assertTrue(path.exists())
        self.assertEqual(len(path.read_text(encoding="utf-8").strip().splitlines()), count + 3)


if __name__ == "__main__":
    unittest.main()