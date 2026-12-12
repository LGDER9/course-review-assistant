# -*- coding: utf-8 -*-
"""
test_cloze.py —— 挖空自测：挑词、挖空、判分、组题

这一层的价值全在"挑对词"上：挖错位置比不做更浪费时间。
所以重点验证 answer 一定出现在正文里、空位一定被替换、认不出术语的句子要跳过。
"""

import unittest

import _bootstrap  # noqa: F401
import cloze
import db
from support import DemoDataTest


class MakeTest(DemoDataTest):
    def _first_point(self, contains=""):
        for point in db.list_knowledge(self.book_id):
            if contains in (point["content"] or ""):
                return point
        return None

    def test_answer_appears_in_original_and_blank_replaces_it(self):
        point = self._first_point("顺序表")
        self.assertIsNotNone(point, "演示数据里没有顺序表那条")
        item = cloze.make(point)
        self.assertIsNotNone(item)
        self.assertIn(cloze.BLANK, item["question"])
        self.assertEqual(item["question"].count(cloze.BLANK), 1, "一条只挖一个空")
        self.assertIn(item["answer"], point["content"])
        self.assertNotIn(item["answer"], item["question"])

    def test_page_is_carried_over(self):
        point = self._first_point("顺序表")
        item = cloze.make(point)
        self.assertEqual(item["page"], point["page_no"])

    def test_generic_subject_is_rejected(self):
        # topic_of 兜底出来的"这条知识点"不是术语，不能拿来挖空
        point = {"id": 1, "chapter": "第1章", "page_no": 1,
                 "content": "这条知识点没有什么结构可言，只是一句很长的说明文字而已。"}
        self.assertEqual(cloze._pick_term(point["content"]), "")
        self.assertIsNone(cloze.make(point))

    def test_short_content_returns_none(self):
        point = {"id": 1, "chapter": "第1章", "page_no": 1, "content": "顺序表很短。"}
        self.assertIsNone(cloze.make(point))

    def test_empty_content_returns_none(self):
        point = {"id": 1, "chapter": "第1章", "page_no": 1, "content": ""}
        self.assertIsNone(cloze.make(point))


class CheckTest(unittest.TestCase):
    def test_exact_match(self):
        self.assertTrue(cloze.check("顺序表", "顺序表"))

    def test_ignores_spaces_and_punctuation(self):
        self.assertTrue(cloze.check(" 顺序表。", "顺序表"))

    def test_empty_answer_is_wrong(self):
        self.assertFalse(cloze.check("", "顺序表"))
        self.assertFalse(cloze.check("   ", "顺序表"))

    def test_partial_word_counts(self):
        # 少写一个字（"顺序" 对 "顺序表"）不算错得太离谱，允许通过
        self.assertTrue(cloze.check("顺序", "顺序表"))

    def test_unrelated_word_is_wrong(self):
        self.assertFalse(cloze.check("链表", "顺序表"))


class BuildTest(DemoDataTest):
    def test_limit_is_respected(self):
        items = cloze.build(self.book_id, limit=3)
        self.assertLessEqual(len(items), 3)
        self.assertTrue(items, "演示数据应该至少能挖出三道")

    def test_chapter_filter(self):
        chapter = db.chapters_of(self.book_id)[0]["chapter"]
        items = cloze.build(self.book_id, chapter=chapter, limit=5)
        self.assertTrue(items)
        for item in items:
            self.assertEqual(item["chapter"], chapter)

    def test_every_item_is_answerable(self):
        for item in cloze.build(self.book_id, limit=8):
            self.assertTrue(item["answer"])
            self.assertIn(cloze.BLANK, item["question"])
            self.assertNotIn("____是什么", item["question"])


if __name__ == "__main__":
    unittest.main()