# -*- coding: utf-8 -*-
"""
test_questions.py —— 卡片正面那句问句

这块最容易"改一条弄坏三条"，所以拿演示教材的 25 条当回归基准：
问句要通顺、要以问号收尾、不能把答案数量抖出来、不能切出半个英文词。
"""

import unittest

import _bootstrap  # noqa: F401
import db
import questions
from support import DemoDataTest, TempDBTest

FINE_TAGS = {questions.TAG_DEF, questions.TAG_LIST, questions.TAG_COMPARE,
             questions.TAG_COMPLEX, questions.TAG_FEATURE, questions.TAG_STEP,
             questions.TAG_USE, questions.TAG_MISC, questions.TAG_CODE}


class QuestionRulesTest(unittest.TestCase):
    """按句式分类，一条规则一个用例。"""

    def test_definition(self):
        text = "顺序表是用一段地址连续的存储单元依次存储线性表的数据元素。"
        self.assertEqual(questions.question_of(text), "顺序表是什么？")
        self.assertEqual(questions.tag_of(text), questions.TAG_DEF)

    def test_single_char_subject(self):
        # 「栈是……」只有一个字的主语，早期版本会把这条漏成特点题
        self.assertEqual(questions.question_of("栈是只允许在一端插入删除的线性表。"),
                         "栈是什么？")

    def test_enumeration_hides_count(self):
        # 原文说"有四种"，问句里不能出现"四"，否则等于送答案
        text = "二叉树的遍历有四种：先序遍历、中序遍历、后序遍历、层次遍历。"
        question = questions.question_of(text)
        self.assertEqual(question, "二叉树的遍历有哪几种？")
        self.assertNotIn("四", question)

    def test_colon_list(self):
        self.assertEqual(questions.question_of("栈的典型应用有：括号匹配、递归、函数调用。"),
                         "栈的典型应用有哪些？")

    def test_compare(self):
        self.assertEqual(questions.question_of("顺序表和链表的区别是常考简答题：……"),
                         "顺序表和链表有什么区别？")

    def test_use(self):
        self.assertEqual(questions.question_of("Dijkstra 算法用于求单源最短路径。"),
                         "Dijkstra 算法用来做什么？")

    def test_complexity(self):
        text = "归并排序的时间复杂度是 O(n log n)，空间复杂度是 O(n)。"
        self.assertIn("时间复杂度", questions.question_of(text))

    def test_step(self):
        self.assertEqual(questions.question_of("拓扑排序针对有向无环图，步骤是每次输出入度 0 的顶点。"),
                         "拓扑排序是怎么做的？")

    def test_explain_with_colon(self):
        text = "用数组实现队列时会出现假溢出：队尾指针到末端，前面还有空位。"
        self.assertEqual(questions.question_of(text), "用数组实现队列时会出现假溢出是怎么回事？")

    def test_pointer_is_not_definition(self):
        # 「指针」里的「指」不能当成"X 指……"的定义句
        question = questions.question_of("链表通过指针把不连续的结点连接起来。")
        self.assertEqual(question, "链表是怎么实现的？")

    def test_divide_into_is_not_enumeration(self):
        # 「划分成」里的"分成"不是列举
        question = questions.question_of("快速排序采用分治思想，每趟选一个基准元素把序列划分成两部分。")
        self.assertEqual(question, "快速排序是怎么实现的？")

    def test_empty_content(self):
        self.assertTrue(questions.question_of("").endswith("？"))

    def test_question_ends_with_mark(self):
        for text in ("栈是线性表。", "哈希表通过哈希函数映射。", "随便一段没有结构的话"):
            self.assertTrue(questions.question_of(text).endswith("？"))

    def test_no_half_english_word(self):
        # 早期版本出过「图的遍历分为深度优先遍历 D」这种把 DFS 切一半的问题
        question = questions.question_of("图的遍历分为深度优先遍历 DFS 和广度优先遍历 BFS。")
        self.assertNotIn(" D", question)
        self.assertNotIn(" B", question)

    def test_code_line_is_not_cut_mid_token(self):
        # 旧版把 "#例如 x = 3.14 print(type(x))" 切成 "#例如 x = 3.14 p"
        text = '#例如 x = 3.14 print(type(x)) x = ”3.14” print(type(x))'
        result = questions.analyze(text)
        self.assertEqual(result["question"], "这段代码在做什么？")
        self.assertEqual(result["tag"], questions.TAG_CODE)
        self.assertNotIn("#", result["question"])

    def test_section_number_is_stripped(self):
        text = "1.2.1 Python 解释器的安装访问 Python 官方网站，下载安装包。"
        question = questions.question_of(text)
        self.assertNotIn("1.2.1", question)
        self.assertIn("解释器", question)

    def test_term_after_chenwei(self):
        # 「A 称为 B」里 B 才是术语，不能把前面一长串修饰语当主语
        text = "在程序运行过程中值不能改变的数据对象称为常量（constant）。"
        self.assertEqual(questions.question_of(text), "常量是什么？")

    def test_unclosed_bracket_subject(self):
        text = "命名规范（PEP 8）：变量/函数用小写字母加下划线。"
        self.assertEqual(questions.question_of(text), "命名规范是什么？")

    def test_compare_drops_count_words(self):
        text = "元组和列表有几点重要的区别：列表元素可以改变，元组不可以。"
        self.assertEqual(questions.question_of(text), "元组和列表有什么区别？")

    def test_topic_is_short(self):
        self.assertEqual(questions.topic_of("顺序表是用一段地址连续的存储单元存储数据元素。"), "顺序表")
        self.assertLessEqual(len(questions.topic_of("排序算法的稳定性指：两个相等元素前后次序不变。")), 12)


class DemoCardsTest(DemoDataTest):
    """演示教材 25 条全部过一遍：通顺、有问号、类型合法。"""

    def test_all_demo_cards(self):
        rows = db.list_knowledge(self.book_id)
        self.assertEqual(len(rows), 25)
        for row in rows:
            result = questions.analyze(row["content"])
            question = result["question"]
            with self.subTest(question=question):
                self.assertTrue(question.endswith("？"), question)
                self.assertLessEqual(len(question), 32, question)
                self.assertIn(result["tag"], FINE_TAGS)
                self.assertTrue(result["subject"], question)
                # 问句不该整段照抄原文
                self.assertLess(len(question), len(row["content"]))

    def test_expected_questions(self):
        """几条改过规则的，钉死在这里，防止以后调规则又回退。"""
        expected = {
            1: "顺序表是什么？",
            6: "用数组实现队列时会出现假溢出是怎么回事？",
            10: "二叉树的遍历有哪几种？",
            16: "Dijkstra 算法用来做什么？",
            17: "拓扑排序是怎么做的？",
            25: "排序算法的稳定性是什么？",
        }
        rows = db.list_knowledge(self.book_id)
        for index, want in expected.items():
            got = questions.question_of(rows[index - 1]["content"])
            with self.subTest(index=index):
                self.assertEqual(got, want)


class QuestionCacheTest(TempDBTest):
    """question 列：能存能清，正文一改就作废。"""

    def setUp(self):
        super().setUp()
        db.add_textbook("T-001", "测试教材")
        book = db.get_textbook("T-001")
        self.book_id = book["id"]
        db.add_knowledge(book["id"], "第1章", "栈是只允许在一端插入删除的线性表。")
        self.kp = db.list_knowledge(book["id"])[0]

    def test_set_and_clear(self):
        db.set_question(self.kp["id"], "栈有什么特点？")
        self.assertEqual(db.get_knowledge(self.kp["id"])["question"], "栈有什么特点？")
        db.clear_question(self.book_id)
        self.assertEqual(db.get_knowledge(self.kp["id"])["question"], "")

    def test_edit_content_drops_question(self):
        db.set_question(self.kp["id"], "旧问句？")
        db.update_knowledge(self.kp["id"], content="队列是只允许一端插入另一端删除的线性表。")
        self.assertEqual(db.get_knowledge(self.kp["id"])["question"], "")


if __name__ == "__main__":
    unittest.main()