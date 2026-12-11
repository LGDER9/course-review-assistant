# -*- coding: utf-8 -*-
"""
mathcheck.py —— 计算题判分

填空题比的是字面，简答题比的是关键词，这两套对计算题都不合适：
标准答案写 1/3，你算成 0.333 就该算对；标准答案写 n*log(n)，你写 n log n 也一样。
这个模块只做一件事：把答案当「数」或「表达式」比，而不是当字符串比。

判分顺序：
1. 两边都能算成一个数 → 按相对误差比（默认 1%）
2. 一边带变量（n、x 之类）→ 在几组采样点上分别算，全都接近才算对
3. 都不是 → 退回普通的去空格、统一符号后比字符串

安全：表达式用 ast 解析后逐节点检查，只允许四则、乘方、取余和一张函数白名单，
不用 eval 的裸字符串入口，题库里写什么都不可能执行到系统命令。
"""

import ast
import math
import re

TOLERANCE = 0.01        # 相对误差 1%，够容忍四舍五入
ABS_TOL = 1e-9          # 接近 0 时用绝对误差，避免除零

FUNCS = {
    "sqrt": math.sqrt, "log": math.log, "ln": math.log, "log10": math.log10,
    "log2": math.log2, "exp": math.exp, "sin": math.sin, "cos": math.cos,
    "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "abs": abs, "fabs": math.fabs, "pow": pow,
}
CONSTS = {"pi": math.pi, "e": math.e}

# 采样点：x / n / t 各取几个不相等的值，避免在 0 或 1 上碰巧相等
SAMPLES = (0.7, 1.3, 2.4, 3.5)

FULLWIDTH = str.maketrans({
    "０": "0", "１": "1", "２": "2", "３": "3", "４": "4",
    "５": "5", "６": "6", "７": "7", "８": "8", "９": "9",
    "．": ".", "，": ",", "；": ";", "：": ":", "＋": "+", "－": "-",
    "＊": "*", "／": "/", "＝": "=", "％": "%", "（": "(", "）": ")",
    "＾": "^", "　": " ",
})

SUPERS = {"²": "**2", "³": "**3", "⁴": "**4", "¹": "**1", "⁰": "**0"}


class MathError(ValueError):
    """表达式看不懂，或者算不出实数结果。"""


# ---------------------------------------------------------------- 清洗
def clean(text):
    """统一全角、上标、乘号，去掉千分位逗号。"""
    if text is None:
        return ""
    value = str(text).translate(FULLWIDTH)
    for old, new in SUPERS.items():
        value = value.replace(old, new)
    value = value.replace("×", "*").replace("÷", "/").replace("−", "-")
    value = value.replace("－", "-").replace("^", "**")
    value = re.sub(r"(?<=\d),(?=\d{3}\b)", "", value)     # 1,234 -> 1234
    value = value.replace("√", "sqrt")
    return value.strip()


def _percent(value):
    """末尾的百分号折成小数：12.5% -> 0.125。"""
    value = value.strip()
    if value.endswith("%"):
        return "(" + value[:-1] + ")/100"
    return value


def _strip_unit(value):
    """把「9.8 m/s」「120 米」这种尾部的单位切掉，只留数字部分。"""
    match = re.match(r"^([\d\.\s\+\-\*/\(\)\^a-zA-Zπ]+?)\s*[^\d\)]+$", value)
    return match.group(1) if match else value


# ---------------------------------------------------------------- 解析
_ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Call,
    ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
    ast.FloorDiv, ast.UAdd, ast.USub,
)


def _check(tree):
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise MathError(f"不支持的写法：{type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS:
                raise MathError("只能用 sqrt / log / sin 这些函数")


def evaluate(text, variables=None):
    """把一段算式算成实数，算不出来抛 MathError。"""
    expr = _percent(clean(text))
    if not expr:
        raise MathError("空答案")
    variables = variables or {}
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise MathError(f"算式写得不对：{expr}") from exc
    _check(tree)
    scope = dict(CONSTS)
    scope.update(FUNCS)
    scope.update(variables)
    try:
        value = eval(compile(tree, "<answer>", "eval"), {"__builtins__": {}}, scope)
    except ZeroDivisionError as exc:
        raise MathError("除以 0") from exc
    except (TypeError, ValueError, OverflowError, NameError) as exc:
        raise MathError(f"算不出来：{exc}") from exc
    if isinstance(value, complex) or not isinstance(value, (int, float)):
        raise MathError("结果不是实数")
    if math.isnan(value) or math.isinf(value):
        raise MathError("结果不是有限数")
    return float(value)


def as_number(text):
    """尽量转成数：整体算不出就剥掉单位再试一次。返回 None 表示不是数。"""
    for candidate in (text, _strip_unit(_percent(clean(text)))):
        try:
            return evaluate(candidate)
        except MathError:
            continue
    return None


def close(a, b, tolerance=TOLERANCE):
    """两个数是否在容差内相等。"""
    scale = max(abs(a), abs(b), 1.0)
    return abs(a - b) <= max(ABS_TOL, tolerance * scale)


# ---------------------------------------------------------------- 判分
def _candidates(text):
    """一个答案里可能写了多个等价写法，用分号隔开，任一对上就算对。"""
    parts = re.split(r"[;；]|或", clean(text))
    return [p.strip() for p in parts if p.strip()]


def _equivalent_expression(expected, actual):
    """带变量的表达式：在几组采样点上分别求值，全都接近才算一样。

    只认 x / n / t 这类短英文变量名。中文词（比如「栈顶」）在 Python 里
    也是合法标识符，不挡住的话两个纯文字答案会被当成含变量的表达式算出相等。
    """
    names = set()
    for text in (expected, actual):
        try:
            tree = ast.parse(_percent(clean(text)), mode="eval")
        except SyntaxError:
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id not in FUNCS and node.id not in CONSTS:
                if not re.fullmatch(r"[a-z][a-z0-9]{0,3}", node.id):
                    return False
                names.add(node.id)
    if not names:
        return False
    for name in names:
        for sample in SAMPLES:
            env = {name: sample}
            try:
                left = evaluate(expected, env)
                right = evaluate(actual, env)
            except MathError:
                return False
            if not close(left, right, tolerance=0.02):
                return False
    return True


def _normalize_text(text):
    value = clean(text).lower()
    value = value.replace(" ", "").replace("·", "*").replace("^", "**")
    return value


def compare(expected, actual, tolerance=TOLERANCE):
    """
    判一道计算题。

    返回 dict：
      ok       是否算对
      kind     "数值" / "表达式" / "文字"
      expected 标准答案算出来的值（拿不到就是 None）
      actual   你写的答案算出来的值（拿不到就是 None）
      diff     相对误差（只在数值比较时有）
      note     给人看的一句话说明
    """
    expected = clean(expected)
    actual = clean(actual)

    if not actual:
        return {"ok": False, "kind": "空", "expected": None, "actual": None,
                "diff": None, "note": "没有填答案。"}

    answers = _candidates(expected)
    got = as_number(actual)

    # 1. 数值比较
    if got is not None:
        values = []
        for item in answers:
            number = as_number(item)
            if number is not None:
                values.append(number)
        if values:
            best = min(values, key=lambda v: abs(v - got) / max(abs(v), abs(got), 1.0))
            diff = abs(best - got) / max(abs(best), abs(got), ABS_TOL)
            ok = close(best, got, tolerance)
            note = (f"标准答案 {best:g}，你算的是 {got:g}，"
                    f"相对误差 {diff * 100:.2f}%（容差 {tolerance * 100:g}%）")
            return {"ok": ok, "kind": "数值", "expected": best, "actual": got,
                    "diff": diff, "note": note}

    # 2. 带变量的表达式比较
    for item in answers:
        try:
            if _equivalent_expression(item, actual):
                return {"ok": True, "kind": "表达式", "expected": None, "actual": None,
                        "diff": None,
                        "note": "两边写法不同，但在多组取值下算出的结果一致。"}
        except (MathError, SyntaxError):
            continue

    # 3. 退回文字比较
    ok = any(_normalize_text(item) == _normalize_text(actual) for item in answers)
    return {"ok": ok, "kind": "文字", "expected": None, "actual": None, "diff": None,
            "note": "认不出数值，按写法比：" + ("一致" if ok else "不一致")}


def describe(result):
    """给界面用的一行话。"""
    head = "✓ 算对了" if result["ok"] else "✗ 不对"
    return f"{head}（{result['kind']}）：{result['note']}"