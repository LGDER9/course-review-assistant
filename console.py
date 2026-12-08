# -*- coding: utf-8 -*-
"""
console.py —— 命令行版的小工具

问一句、确认一次、画根线，这些散在每个菜单里的小动作集中在这里，
flows.py 和 main.py 都从这里取，避免同一句提示两种写法。
"""

import re


# ================================================================ 通用工具
def line(char="─", width=60):
    print(char * width)


def title(text):
    print()
    line("═")
    print(f"  {text}")
    line("═")


def pause():
    try:
        input("\n按回车键返回…")
    except (EOFError, KeyboardInterrupt):
        pass


def ask(prompt):
    """读输入；Ctrl+C / Ctrl+Z 返回 None，由调用方退出。"""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def confirm(prompt):
    answer = ask(prompt)
    return answer is not None and answer.lower() in ("y", "yes", "是", "1")


def clean_path(text):
    """去掉拖拽文件时自动带上的引号。"""
    if not text:
        return ""
    return text.strip().strip('"').strip("'").strip()


def normalize_answer(text):
    """判分前统一格式：去空格、去标点、转小写。"""
    text = (text or "").strip().lower()
    return re.sub(r"[\s，。、；：;,.:!?！？（）()【】\[\]\"'“”‘’…—\-]", "", text)
