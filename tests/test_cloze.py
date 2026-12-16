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
        self.assertIn(cloze.blank_for(item["answer"]), item["question"])
        self.assertEqual(item["question"].count(cloze.blank_for(item["answer"])), 1, "一条只挖一个空")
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

    def test_repeated_term_in_same_sentence_is_blanked_everywhere(self):
        # 同一句里出现两次时，后一次不能把答案露出来
        point = {"id": 1, "chapter": "第1章", "page_no": 1,
                 "content": "顺序表是线性表的一种，顺序表支持按下标随机访问，这一点和链表不同。"}
        item = cloze.make(point)
        self.assertIsNotNone(item)
        self.assertNotIn("顺序表", item["question"])
        self.assertGreaterEqual(item["question"].count(cloze.blank_for(item["answer"])), 2)
        self.assertEqual(item["answer"], "顺序表")

    def test_only_the_sentence_with_the_term_is_kept(self):
        # 一条知识点里「常量」出现五次，全挖出来会变成一屏横线；只留第一句
        point = {"id": 1, "chapter": "第1章", "page_no": 22,
                 "content": ("在程序运行过程中值不能改变的数据对象称为常量（constant）。"
                             "常量按其值的表示形式区分它的类型。"
                             "例如，0、435、-78是整型常量，-5.8、3.14159、1.0是实型常量。"
                             "‘410083’、‘Python’是字符串常量，有引号！")}
        item = cloze.make(point)
        self.assertIsNotNone(item)
        self.assertEqual(item["question"].count(cloze.blank_for(item["answer"])), 1)
        self.assertIn("constant", item["question"])
        self.assertIn("2 个字", item["question"])
        self.assertNotIn("整型", item["question"], "后面的句子不该跟着搬进来")
        self.assertNotIn("整型", item["content"], "反馈里的原文也只留这一句")
        self.assertEqual(item["answer"], "常量")

    def test_compound_phrase_is_rejected(self):
        # 挖掉「顺序表和链表」会留下「的区别是……」，答案不唯一
        self.assertFalse(cloze._usable("顺序表和链表", "顺序表和链表的区别是常考简答题。"))
        # 短术语里的「与」「或」不能误伤
        self.assertTrue(cloze._usable("异或", "异或是一种位运算。"))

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

    def test_related_but_different_term_is_wrong(self):
        # 「数组」和「顺序表」在同义词组里，但挖空要的是原文那个词
        self.assertFalse(cloze.check("数组", "顺序表"))

    def test_only_the_first_two_chars_is_not_enough(self):
        # 「时间」不能顶「时间复杂度」：只写开头两个字不等于记住了
        self.assertFalse(cloze.check("时间", "时间复杂度"))
        self.assertTrue(cloze.check("时间复杂度", "时间复杂度"))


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
            self.assertIn(cloze.blank_for(item["answer"]), item["question"])
            self.assertNotIn("____是什么", item["question"])

    def test_due_points_come_before_future_ones(self):
        # 排到以后的知识点不该插在到期队列前面：挖空要和「今日复习」同一条队
        point = db.list_knowledge(self.book_id)[0]
        with db.get_conn() as conn:
            conn.execute("UPDATE knowledge_point SET due_date = ? WHERE id = ?",
                         ("2099-01-01", point["id"]))
        items = cloze.build(self.book_id, limit=6)
        self.assertTrue(items)
        self.assertTrue(all(item["due"] for item in items))
        self.assertNotIn(point["id"], [item["kp_id"] for item in items])
        self.assertIn("content", items[0], "反馈要能显示完整原句")


if __name__ == "__main__":
    unittest.main()