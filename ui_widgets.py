# -*- coding: utf-8 -*-
"""
ui_widgets.py —— 界面零件

字体、颜色、只读文本框、分隔线。主窗口和弹窗都用这一份，
改配色只改这里，不会出现两处颜色不一致。
"""

import tkinter as tk

FONT = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_BIG = ("Microsoft YaHei UI", 16, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 11, "bold")

BG = "#f4f5f7"
CARD = "#ffffff"
MUTED = "#6b7280"
BLUE = "#2b6cb0"
RED = "#c53030"
GREEN = "#2f855a"
ORANGE = "#b7791f"

SUPPORTED = (".txt", ".md", ".pdf", ".pptx")


def read_only_text(parent, height=8, bg=CARD, wrap="word", **kw):
    """只读文本框：平时不能编辑，需要写入时临时打开。"""
    widget = tk.Text(
        parent, height=height, wrap=wrap, font=FONT, bg=bg,
        relief="flat", padx=10, pady=8, highlightthickness=0, **kw
    )
    widget.configure(state="disabled")
    return widget


def set_text(widget, content):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", content)
    widget.configure(state="disabled")


def hline(parent):
    tk.Frame(parent, height=1, bg="#e2e5e9").pack(fill="x", padx=14, pady=4)
