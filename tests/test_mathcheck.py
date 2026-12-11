# -*- coding: utf-8 -*-
"""
test_mathcheck.py —— 计算题判分

重点验三件事：
1. 数值比较按容差，1/3 和 0.333 是一回事
2. 带变量的表达式按采样点比，n*log(n) 和 log(n)*n 是一回事
3. 题库里的答案串不能变成代码，__import__ 这种必须被挡住
"""

import math
import unittest

import _bootstrap  # noqa: F401
import mathcheck


class EvaluateTest(unittest.TestCase):
    def test_plain_number(self):
        self.assertAlmostEqual(mathcheck.evaluate("1020"), 1020.0)

    def test_expression(self):
        self.assertAlmostEqual(mathcheck.evaluate("1000+(6-1)*4"), 1020.0)

    def test_fraction_and_power(self):
        self.assertAlmostEqual(mathcheck.evaluate("1/3"), 1 / 3)
        self.assertAlmostEqual(mathcheck.evaluate("2^10"), 1024.0)

    def test_thousand_separator(self):
        self.assertAlmostEqual(mathcheck.evaluate("1,234"), 1234.0)

    def test_percent(self):
        self.assertAlmostEqual(mathcheck.evaluate("12.5%"), 0.125)

    def test_functions_and_constants(self):
        self.assertAlmostEqual(mathcheck.evaluate("sqrt(16)+1"), 5.0)
        self.assertAlmostEqual(mathcheck.evaluate("pi"), math.pi)
        self.assertAlmostEqual(mathcheck.evaluate("log2(8)+1"), 4.0)

    def test_fullwidth_and_superscript(self):
        self.assertAlmostEqual(mathcheck.evaluate("２＾１０"), 1024.0)
        self.assertAlmostEqual(mathcheck.evaluate("2²"), 4.0)

    def test_bad_input(self):
        for text in ("", "abc", "1/0", "2+*3"):
            with self.assertRaises(mathcheck.MathError):
                mathcheck.evaluate(text)

    def test_no_code_execution(self):
        """答案里写什么都不能执行代码。"""
        for evil in ("__import__('os').system('echo 1')",
                     "exec('print(1)')",
                     "open('x','w')",
                     "(1).__class__"):
            with self.assertRaises(mathcheck.MathError):
                mathcheck.evaluate(evil)


class CompareTest(unittest.TestCase):
    def test_same_value_different_form(self):
        result = mathcheck.compare("1/3", "0.333")
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "数值")

    def test_out_of_tolerance(self):
        result = mathcheck.compare("1020", "1000")
        self.assertFalse(result["ok"])
        self.assertGreater(result["diff"], 0.01)

    def test_unit_is_ignored(self):
        self.assertTrue(mathcheck.compare("9.8", "9.8 m/s")["ok"])

    def test_expression_with_variable(self):
        result = mathcheck.compare("n*log(n)", "log(n)*n")
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "表达式")

    def test_expression_not_equal(self):
        self.assertFalse(mathcheck.compare("n*log(n)", "n*log(2*n)")["ok"])

    def test_alternatives(self):
        """标准答案写了两种写法，对上一个就算对。"""
        self.assertTrue(mathcheck.compare("1/3；0.333", "0.3333")["ok"])

    def test_text_fallback(self):
        result = mathcheck.compare("栈顶", "栈顶")
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "文字")

    def test_empty_answer(self):
        self.assertFalse(mathcheck.compare("1020", "")["ok"])


class DescribeTest(unittest.TestCase):
    def test_describe_mentions_relative_error(self):
        text = mathcheck.describe(mathcheck.compare("1020", "1000"))
        self.assertIn("相对误差", text)
        self.assertIn("✗", text)