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

# 配色：三套可选主题，都在这里定义，切主题不用改别的文件。
# 共同点：白卡片 + 低饱和主色 + 一条主色细线收口，避免大面积深色块压画面。
PALETTES = {
    "mist": {
        "label": "冷白",
        "BG": "#eef1f4", "CARD": "#ffffff", "WASH": "#f4f6f9",
        "MUTED": "#58636f", "BLUE": "#274b6d", "RED": "#a8504a",
        "GREEN": "#3d6b52", "ORANGE": "#a9782f", "INK": "#191c20",
        "BORDER": "#e4e7ec", "SOFT": "#eef1f5", "BLUE_DARK": "#1b3d59",
        "RED_DARK": "#833c37", "ORANGE_DARK": "#825a20", "GREEN_DARK": "#2c523d",
        "ACCENT_LIGHT": "#e9eff6", "GOLD": "#c07a45",
        "TAB_INK": "#3c4654",
        "HEADER": "#ffffff", "HEADER_MUTED": "#58636f", "HEADER_INK": "#191c20",
    },
    "navy": {
        "label": "夜蓝",
        "BG": "#e9eef5", "CARD": "#ffffff", "WASH": "#f2f5fa",
        "MUTED": "#56616e", "BLUE": "#244a75", "RED": "#a14b46",
        "GREEN": "#356753", "ORANGE": "#a3742c", "INK": "#121922",
        "BORDER": "#d9e0ea", "SOFT": "#e4ebf4", "BLUE_DARK": "#183453",
        "RED_DARK": "#7d3834", "ORANGE_DARK": "#7d571f", "GREEN_DARK": "#254c3c",
        "ACCENT_LIGHT": "#dde8f5", "GOLD": "#b9864a",
        "TAB_INK": "#354254",
        "HEADER": "#fbfcfe", "HEADER_MUTED": "#56616e", "HEADER_INK": "#121922",
    },
    "sand": {
        "label": "暖砂",
        "BG": "#f6f2ea", "CARD": "#fffefb", "WASH": "#f7f3ec",
        "MUTED": "#6a625a", "BLUE": "#8a5a3b", "RED": "#a5504a",
        "GREEN": "#4b6b4f", "ORANGE": "#a8782c", "INK": "#221d18",
        "BORDER": "#e6ded1", "SOFT": "#efe8dc", "BLUE_DARK": "#6d452c",
        "RED_DARK": "#813d38", "ORANGE_DARK": "#7e5a20", "GREEN_DARK": "#3a5340",
        "ACCENT_LIGHT": "#f0e4d6", "GOLD": "#b07d3f",
        "TAB_INK": "#4a4038",
        "HEADER": "#fffdf9", "HEADER_MUTED": "#6a625a", "HEADER_INK": "#221d18",
    },
}
DEFAULT_PALETTE = "mist"

# 当前生效值：模块加载时先套默认主题，之后 use_palette() 会同时改掉
# ui_widgets / gui / gui_tabs / dialogs 里的同名常量，再重建窗口就换色了。
_ACTIVE = PALETTES[DEFAULT_PALETTE]
BG = _ACTIVE["BG"]
CARD = _ACTIVE["CARD"]
WASH = _ACTIVE["WASH"]
MUTED = _ACTIVE["MUTED"]
BLUE = _ACTIVE["BLUE"]
RED = _ACTIVE["RED"]
GREEN = _ACTIVE["GREEN"]
ORANGE = _ACTIVE["ORANGE"]
INK = _ACTIVE["INK"]
BORDER = _ACTIVE["BORDER"]
SOFT = _ACTIVE["SOFT"]
BLUE_DARK = _ACTIVE["BLUE_DARK"]
RED_DARK = _ACTIVE["RED_DARK"]
ORANGE_DARK = _ACTIVE["ORANGE_DARK"]
GREEN_DARK = _ACTIVE["GREEN_DARK"]
ACCENT_LIGHT = _ACTIVE["ACCENT_LIGHT"]
GOLD = _ACTIVE["GOLD"]
HEADER = _ACTIVE["HEADER"]
TAB_INK = _ACTIVE["TAB_INK"]
HEADER_MUTED = _ACTIVE["HEADER_MUTED"]
HEADER_INK = _ACTIVE["HEADER_INK"]

current_palette = DEFAULT_PALETTE


def palette_label(name):
    return PALETTES.get(name, PALETTES[DEFAULT_PALETTE])["label"]


def use_palette(name):
    """
    切换主题：把颜色常量写回所有已经 import 过它们的模块。

    各模块用的是 `from ui_widgets import BG`，只改 ui_widgets 自己没用；
    所以这里遍历已经加载的界面模块，有同名属性就一起改，改完由调用方重建窗口。
    """
    global current_palette
    import sys
    if name not in PALETTES:
        name = DEFAULT_PALETTE
    values = PALETTES[name]
    for module_name in ("ui_widgets", "gui", "gui_tabs", "dialogs"):
        module = sys.modules.get(module_name)
        if module is None:
            continue
        for key, value in values.items():
            if key != "label" and hasattr(module, key):
                setattr(module, key, value)
    current_palette = name
    return name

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

    # 页签：选中的用实心主色块压住画面，未选中的文字要够深，不能灰成一片
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(2, 10, 2, 0),
                    lightcolor=BG, darkcolor=BG, bordercolor=BG, fieldbackground=BG)
    style.configure("TNotebook.Tab", background=BG, foreground=TAB_INK,
                    padding=(24, 10), font=FONT, borderwidth=0,
                    lightcolor=BG, darkcolor=BG, bordercolor=BG)
    style.map("TNotebook.Tab",
              font=[("selected", ("Microsoft YaHei UI", 10, "bold"))],
              background=[("selected", BLUE), ("active", ACCENT_LIGHT)],
              foreground=[("selected", "#ffffff"), ("active", BLUE_DARK)],
              lightcolor=[("selected", BLUE)],
              darkcolor=[("selected", BLUE)],
              bordercolor=[("selected", BLUE)])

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
    # 卡片右上角的小行动按钮：实心主色，主操作要一眼看到
    style.configure("CardAction.TButton", background=BLUE, foreground="#ffffff",
                    borderwidth=0, padding=(12, 6),
                    font=("Microsoft YaHei UI", 9, "bold"))
    style.map("CardAction.TButton",
              background=[("active", BLUE_DARK), ("disabled", SOFT)],
              foreground=[("active", "#ffffff"), ("disabled", MUTED)])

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
                  background=[("active", dark), ("disabled", "#eceff3")],
                  foreground=[("active", "white"), ("disabled", "#b3b7ae")])

    # 页头里的教材下拉框：白底细边，跟页头融在一起
    style.configure("Header.TCombobox", fieldbackground=WASH, background=WASH,
                    foreground=INK, arrowcolor=MUTED, bordercolor=BORDER,
                    padding=5, borderwidth=1)
    style.map("Header.TCombobox",
              background=[("readonly", WASH), ("active", SOFT)],
              lightcolor=[("readonly", WASH)],
              darkcolor=[("readonly", WASH)],
              fieldbackground=[("readonly", WASH)],
              foreground=[("readonly", INK)],
              selectbackground=[("readonly", WASH)],
              selectforeground=[("readonly", INK)],
              bordercolor=[("focus", BLUE)])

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
    style.configure("Treeview.Heading", background=SOFT, foreground=BLUE,
                    font=("Microsoft YaHei UI", 9, "bold"), relief="flat",
                    borderwidth=0, padding=(6, 9))
    style.map("Treeview",
              background=[("selected", ACCENT_LIGHT)],
              foreground=[("selected", BLUE_DARK)])
    style.map("Treeview.Heading", background=[("active", SOFT)])

    # 进度条：细一点，别抢视线
    style.configure("Thin.Horizontal.TProgressbar", troughcolor="#e6e9ee", background=BLUE,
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
                       troughcolor=bg, bg="#d5dae1", activebackground="#c2c9d2")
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
