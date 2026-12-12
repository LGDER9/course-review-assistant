# -*- coding: utf-8 -*-
"""
ui_widgets.py —— 界面零件

字体、颜色、只读文本框、分隔线。主窗口和弹窗都用这一份，
改配色只改这里，不会出现两处颜色不一致。
"""

import tkinter as tk
from tkinter import ttk

FONT = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_BIG = ("Microsoft YaHei UI", 16, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 11, "bold")
FONT_HUGE = ("Microsoft YaHei UI", 20, "bold")

BG = "#f4f5f7"
CARD = "#ffffff"
MUTED = "#6b7280"
BLUE = "#2b6cb0"
RED = "#c53030"
GREEN = "#2f855a"
ORANGE = "#b7791f"

# 这一版加进来的：文字色、描边、浅底
INK = "#1f2430"
BORDER = "#e4e7ec"
SOFT = "#f0f2f5"
BLUE_DARK = "#1f5b96"
RED_DARK = "#9b2226"
ORANGE_DARK = "#965f13"
GREEN_DARK = "#276749"

SUPPORTED = (".txt", ".md", ".pdf", ".pptx", ".docx")


def apply_theme(root):
    """
    统一按钮、页签、输入框的观感。

    tkinter 默认主题在 Windows 上是「vista」，按钮颜色改不动；
    换成「clam」之后才能给按钮上色、把页签做成平的样子。
    只在这里设一次，所有窗口都跟着变。
    """
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", font=FONT, background=BG, foreground=INK)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=INK)
    style.configure("Card.TFrame", background=CARD)

    # 页签：未选中是浅灰底，选中是白底 + 蓝字
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(2, 8, 2, 0),
                    lightcolor=BG, darkcolor=BG, bordercolor=BG, fieldbackground=BG)
    style.configure("TNotebook.Tab", background=BG, foreground=MUTED,
                    padding=(20, 10), font=FONT, borderwidth=0,
                    lightcolor=BG, darkcolor=BG, bordercolor=BG)
    style.map("TNotebook.Tab",
              background=[("selected", CARD)],
              foreground=[("selected", BLUE)],
              lightcolor=[("selected", CARD)],
              darkcolor=[("selected", CARD)],
              bordercolor=[("selected", CARD)])

    # 普通按钮（各页签里那些）
    style.configure("TButton", background="#e9edf2", foreground=INK, borderwidth=0,
                    padding=(13, 7), font=FONT)
    style.map("TButton",
              background=[("active", "#dde3ea"), ("disabled", "#f1f3f6")],
              foreground=[("disabled", "#aab2bc")])

    # 主要动作：实心蓝
    style.configure("Primary.TButton", background=BLUE, foreground="white",
                    borderwidth=0, padding=(18, 9), font=FONT)
    style.map("Primary.TButton",
              background=[("active", BLUE_DARK), ("disabled", "#c9d6e3")],
              foreground=[("disabled", "#f2f6fa")])

    # 次要动作：白底描边感（没有边框，用浅灰底区分）
    style.configure("Ghost.TButton", background=CARD, foreground=MUTED,
                    borderwidth=0, padding=(14, 8), font=FONT)
    style.map("Ghost.TButton",
              background=[("active", SOFT), ("disabled", CARD)],
              foreground=[("active", INK), ("disabled", "#b8bfc8")])

    # 三档反馈：平时就是彩色的，没看答案时变灰
    for color, dark, name in ((RED, RED_DARK, "Grade1.TButton"),
                              (ORANGE, ORANGE_DARK, "Grade2.TButton"),
                              (GREEN, GREEN_DARK, "Grade3.TButton")):
        style.configure(name, background=color, foreground="white",
                        borderwidth=0, padding=(16, 9), font=FONT)
        style.map(name,
                  background=[("active", dark), ("disabled", "#e9ecf0")],
                  foreground=[("active", "white"), ("disabled", "#aab2bc")])

    # 输入框与下拉框：白底、轻微内边距
    style.configure("TEntry", fieldbackground=CARD, padding=6, borderwidth=1,
                    relief="solid", bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
    style.configure("TCombobox", padding=5, fieldbackground=CARD, background=CARD,
                    arrowcolor=MUTED, borderwidth=1)
    style.map("TCombobox",
              fieldbackground=[("readonly", CARD)],
              selectbackground=[("readonly", CARD)],
              selectforeground=[("readonly", INK)])

    # 表格：行高比默认高一些，表头浅灰、选中行浅蓝
    style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=INK,
                    borderwidth=0, rowheight=30, font=FONT)
    style.configure("Treeview.Heading", background=SOFT, foreground=MUTED,
                    font=("Microsoft YaHei UI", 9, "bold"), relief="flat",
                    borderwidth=0, padding=(6, 9))
    style.map("Treeview",
              background=[("selected", "#e3edfa")],
              foreground=[("selected", BLUE)])
    style.map("Treeview.Heading", background=[("active", SOFT)])

    # 进度条：细一点，别抢视线
    style.configure("Thin.Horizontal.TProgressbar", troughcolor="#dbe1e9", background=BLUE,
                    thickness=7, borderwidth=0, lightcolor=BLUE, darkcolor=BLUE)
    return style


def scroll_pair(container, widget, bg=CARD):
    """
    给已经建好的 Text / Listbox / Treeview 配一条竖向滚动条。

    必须先把容器建出来，再用这个容器当 widget 的父级，最后调这个函数：
    widget 用 side="left" 打包，滚动条贴右边。原来滚轮能滚、但没有可见的条，
    内容一多就不知道下面还有没有。
    """
    bar = tk.Scrollbar(container, orient="vertical", command=widget.yview,
                       width=13, bd=0, relief="flat", highlightthickness=0,
                       troughcolor=bg, bg="#d9dee6", activebackground="#c3cad4")
    widget.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    return bar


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
