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

# 配色：暖纸底 + 墨绿主色 + 铜色点缀。
# 不用高饱和的蓝，是因为长时间看复习材料，纯白底 + 亮蓝很刺眼；
# 暖灰底配低饱和的绿，接近纸质书的观感，截图放到 README 里也不显得“廉价”。
BG = "#f4f1ea"          # 页面底色：暖纸
CARD = "#ffffff"        # 卡片
WASH = "#f8f6f1"        # 卡片里的浅底（答案区、批改区）
MUTED = "#757a72"       # 次要文字
BLUE = "#2e5b52"        # 主色：墨绿（变量名沿用 BLUE，改色不用全项目替换）
RED = "#a64a42"
GREEN = "#3f6b4f"
ORANGE = "#a87a34"

INK = "#1f2320"         # 正文近黑
BORDER = "#ded8cb"      # 描边：偏暖的灰
SOFT = "#ede9e0"        # 浅底
BLUE_DARK = "#1f403a"
RED_DARK = "#853a34"
ORANGE_DARK = "#855d26"
GREEN_DARK = "#2f523c"
ACCENT_LIGHT = "#dde9e4"   # 选中行 / 标签底
GOLD = "#b08a56"           # 铜色，只用在页头细线和极少数强调
HEADER = "#1c2825"         # 页头深墨绿
HEADER_MUTED = "#a9bcb4"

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
                    padding=(22, 11), font=FONT, borderwidth=0,
                    lightcolor=BG, darkcolor=BG, bordercolor=BG)
    style.map("TNotebook.Tab",
              font=[("selected", ("Microsoft YaHei UI", 10, "bold"))],
              background=[("selected", CARD)],
              foreground=[("selected", BLUE)],
              lightcolor=[("selected", CARD)],
              darkcolor=[("selected", CARD)],
              bordercolor=[("selected", CARD)])

    # 普通按钮（各页签里那些）
    style.configure("TButton", background=SOFT, foreground=INK, borderwidth=0,
                    padding=(14, 7), font=FONT)
    style.map("TButton",
              background=[("active", "#e3ded2"), ("disabled", "#f1eee7")],
              foreground=[("disabled", "#b3b7ae")])

    # 主要动作：实心蓝
    style.configure("Primary.TButton", background=BLUE, foreground="white",
                    borderwidth=0, padding=(18, 9), font=FONT)
    style.map("Primary.TButton",
              background=[("active", BLUE_DARK), ("disabled", "#c3d2cd")],
              foreground=[("disabled", "#f2f6fa")])

    # 次要动作：白底描边感（没有边框，用浅灰底区分）
    style.configure("Ghost.TButton", background=CARD, foreground=INK,
                    borderwidth=0, padding=(14, 8), font=FONT)
    style.map("Ghost.TButton",
              background=[("active", SOFT), ("disabled", CARD)],
              foreground=[("active", INK), ("disabled", "#b6b9b0")])

    # 三档反馈：平时就是彩色的，没看答案时变灰
    for color, dark, name in ((RED, RED_DARK, "Grade1.TButton"),
                              (ORANGE, ORANGE_DARK, "Grade2.TButton"),
                              (GREEN, GREEN_DARK, "Grade3.TButton")):
        style.configure(name, background=color, foreground="white",
                        borderwidth=0, padding=(16, 9), font=FONT)
        style.map(name,
                  background=[("active", dark), ("disabled", "#eae6dd")],
                  foreground=[("active", "white"), ("disabled", "#b3b7ae")])

    # 页头里的教材下拉框：深底浅字，跟页头融在一起
    style.configure("Header.TCombobox", fieldbackground="#26332f", background="#26332f",
                    foreground="#e8eee9", arrowcolor=HEADER_MUTED, bordercolor="#3a4a45",
                    padding=5, borderwidth=1)
    style.map("Header.TCombobox",
              background=[("readonly", "#26332f"), ("active", "#2f3f3a")],
              lightcolor=[("readonly", "#26332f")],
              darkcolor=[("readonly", "#26332f")],
              fieldbackground=[("readonly", "#26332f")],
              foreground=[("readonly", "#e8eee9")],
              selectbackground=[("readonly", "#26332f")],
              selectforeground=[("readonly", "#e8eee9")],
              bordercolor=[("focus", GOLD)])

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
              background=[("selected", ACCENT_LIGHT)],
              foreground=[("selected", BLUE_DARK)])
    style.map("Treeview.Heading", background=[("active", SOFT)])

    # 进度条：细一点，别抢视线
    style.configure("Thin.Horizontal.TProgressbar", troughcolor="#e4ded3", background=BLUE,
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
                       troughcolor=bg, bg="#d8d2c5", activebackground="#c4bcab")
    widget.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    return bar


def read_only_text(parent, height=8, bg=CARD, wrap="word", **kw):
    """只读文本框：平时不能编辑，需要写入时临时打开。

    需要描边时传 highlightthickness=1，颜色默认用 BORDER（淡灰棕），
    这样白卡上的一块浅色区域有边界，不像“没加载出来”。
    """
    hl = kw.pop("highlightthickness", 0)
    hl_bg = kw.pop("highlightbackground", BORDER)
    widget = tk.Text(
        parent, height=height, wrap=wrap, font=FONT, bg=bg,
        relief="flat", padx=10, pady=8,
        highlightthickness=hl, highlightbackground=hl_bg, highlightcolor=hl_bg, **kw
    )
    widget.configure(state="disabled")
    return widget


def set_text(widget, content):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", content)
    widget.configure(state="disabled")


def hline(parent):
    tk.Frame(parent, height=1, bg=BORDER).pack(fill="x", padx=14, pady=4)
