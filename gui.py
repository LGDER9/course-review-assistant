# -*- coding: utf-8 -*-
"""
gui.py —— 图形界面版本（tkinter，Python 自带，不需要额外安装）

和命令行的 main.py 用的是同一套 db / search / srs / file_parser，
只是把交互从「敲数字」换成了「点按钮」。两个入口可以混着用，数据是同一份。

主窗口、教材切换、全局快捷键在这个文件；六个页签在 gui_tabs.py。

运行：
    python gui.py
"""

import sys
import tkinter as tk
from tkinter import ttk

import app_state
import config
import db
import ui_widgets
from gui_tabs import FocusTab, ImportTab, QuizTab, ReviewTab, SearchTab, StatsTab
from ui_widgets import (
    BG, BLUE, FONT, FONT_SMALL, HEADER, HEADER_INK, HEADER_MUTED, INK, apply_theme,
)


def pick_book_index(books, want):
    """按教材编号找下拉框位置；没有偏好就停在最近新建的那本，编号没了（书被删）再回第一本。"""
    if not books:
        return 0
    if not want:
        return len(books) - 1
    for index, row in enumerate(books):
        if row["book_code"] == want:
            return index
    return 0


# ================================================================ 主窗口
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("课程复习助手 · 图形版")
        self.geometry("1180x800")
        self.minsize(980, 660)
        self.configure(bg=BG)
        ui_widgets.use_palette(app_state.get_theme())
        apply_theme(self)
        db.init_db()

        self.books = []
        self.book = None

        self._build_header()
        self._build_body()
        self.reload_books()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        """关窗前记一下窗口位置，下次打开不用重新拖。"""
        try:
            geo = (f"{self.winfo_width()}x{self.winfo_height()}"
                   f"+{self.winfo_rootx()}+{self.winfo_rooty()}")
            app_state.set_window(geo)
        except Exception:
            pass
        self.destroy()

    # ------------------------------------------------ 顶部：教材切换
    def _build_header(self):
        bar = tk.Frame(self, bg=HEADER)
        bar.pack(fill="x")
        tk.Label(bar, text="课程复习助手", bg=HEADER, fg=HEADER_INK,
                 font=("Microsoft YaHei UI", 16, "bold")).pack(side="left", padx=24, pady=15)
        tk.Label(bar, text="本地知识库　·　间隔重复　·　离线可用", bg=HEADER, fg=HEADER_MUTED,
                 font=FONT_SMALL).pack(side="left", padx=(0, 10), pady=(7, 0))

        self.book_var = tk.StringVar()
        self.book_box = ttk.Combobox(bar, textvariable=self.book_var,
                                     state="readonly", width=38, font=FONT,
                                     style="Header.TCombobox")
        self.book_box.pack(side="right", padx=(8, 22), pady=15)
        self.book_box.bind("<<ComboboxSelected>>", self._on_book_change)
        # 标出总数，避免下拉框只看得到当前那本、以为别的教材丢了
        self.book_label = tk.Label(bar, text="当前教材", bg=HEADER, fg=HEADER_MUTED, font=FONT)
        self.book_label.pack(side="right")

        self.palette_var = tk.StringVar(value=ui_widgets.palette_label(ui_widgets.current_palette))
        self.palette_box = ttk.Combobox(bar, textvariable=self.palette_var, state="readonly",
                                        width=6, font=FONT_SMALL, style="Header.TCombobox",
                                        values=[item["label"] for item in ui_widgets.PALETTES.values()])
        self.palette_box.pack(side="right", padx=(10, 6))
        self.palette_box.bind("<<ComboboxSelected>>", self._on_palette_change)
        tk.Label(bar, text="配色", bg=HEADER, fg=HEADER_MUTED, font=FONT_SMALL).pack(side="right")

        # 白页头下一条石青细线，给顶部一个收口，不靠深色块压画面
        tk.Frame(self, height=2, bg=BLUE).pack(fill="x")

    def _build_body(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=(10, 12))

        self.tab_review = ReviewTab(self.notebook, self)
        self.tab_search = SearchTab(self.notebook, self)
        self.tab_import = ImportTab(self.notebook, self)
        self.tab_quiz = QuizTab(self.notebook, self)
        self.tab_focus = FocusTab(self.notebook, self)
        self.tab_stats = StatsTab(self.notebook, self)

        for tab, label in (
            (self.tab_review, "  今日复习  "),
            (self.tab_search, "  知识点检索  "),
            (self.tab_import, "  资料导入  "),
            (self.tab_quiz, "  习题练习  "),
            (self.tab_focus, "  复习重点  "),
            (self.tab_stats, "  学习统计  "),
        ):
            self.notebook.add(tab, text=label)

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    # ------------------------------------------------ 教材
    def reload_books(self, select=None):
        self.books = list(db.list_textbooks())
        if hasattr(self, "book_label"):
            self.book_label.configure(text=f"当前教材（{len(self.books)} 本）")
        labels = [f"[{row['book_code']}] {row['book_name']}" for row in self.books]
        self.book_box.configure(values=labels)

        if not self.books:
            self.book = None
            self.book_var.set("（还没有教材）")
            self.refresh_all()
            return

        # 记不住上次选的是哪本，每次重开都跳回第一本，用户会以为新教材丢了。
        want = select or (self.book["book_code"] if self.book else None)
        want = want or app_state.current_book_code
        index = pick_book_index(self.books, want)
        self.book_box.current(index)
        self.book = self.books[index]
        app_state.switch_book(self.book["book_code"])
        self.refresh_all()

    def _on_palette_change(self, _event=None):
        """换配色：存下选择，改模块常量，再把整个界面按新颜色重建一遍。"""
        label = self.palette_var.get()
        key = next((k for k, v in ui_widgets.PALETTES.items() if v["label"] == label), None)
        if not key:
            return
        app_state.set_theme(key)
        ui_widgets.use_palette(key)
        apply_theme(self)
        self._rebuild_ui()

    def _rebuild_ui(self):
        self.configure(bg=BG)
        for child in list(self.winfo_children()):
            child.destroy()
        self._build_header()
        self._build_body()
        self.reload_books()

    def _on_book_change(self, _event=None):
        index = self.book_box.current()
        if 0 <= index < len(self.books):
            self.book = self.books[index]
            app_state.switch_book(self.book["book_code"])
        self.refresh_all()

    def _on_tab_change(self, _event=None):
        tab = self.notebook.nametowidget(self.notebook.select())
        if hasattr(tab, "refresh"):
            tab.refresh()

    def refresh_all(self):
        for tab in (self.tab_review, self.tab_search, self.tab_import,
                    self.tab_quiz, self.tab_focus, self.tab_stats):
            try:
                tab.refresh()
            except Exception as exc:      # 单个页签出错不影响其它页
                print("刷新失败：", exc)

    # ------------------------------------------------ 键盘快捷键
    def _bind_keys(self):
        self.bind("<space>", lambda e: self._review_key("space"))
        for key in ("1", "2", "3"):
            self.bind(f"<Key-{key}>", lambda e, g=int(key): self._review_key(g))

    def _review_key(self, which):
        if self.notebook.nametowidget(self.notebook.select()) is not self.tab_review:
            return
        focused = self.focus_get()
        if isinstance(focused, (tk.Entry, ttk.Entry, tk.Text)):
            return                        # 正在输入框里打字，不要抢按键
        if which == "space":
            self.tab_review.on_space()
        else:
            self.tab_review.grade(which)


# ================================================================ 入口
def _enable_dpi_awareness():
    """
    告诉 Windows「我自己会按缩放渲染」。
    不声明的话，系统会把 100% 的位图在 150% 屏幕上直接拉大，看起来一片糊。
    """
    if sys.platform != "win32":
        return
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def _scale_for_dpi(app):
    """
    声明 DPI 感知之后，Tk 的字体得按实际 DPI 换算，否则字会变小一圈；
    窗口尺寸也要跟着放大一倍缩放比例，不然字大了、框没大，内容就挤成一团。
    """
    try:
        dpi = app.winfo_fpixels("1i")
    except Exception:
        return
    app.tk.call("tk", "scaling", max(1.0, dpi / 72.0))   # 96 DPI → 1.33，和默认一致

    factor = max(1.0, dpi / 96.0)
    if factor < 1.05:
        return
    # 放大后的窗口不能比屏幕还高，超了就往回收
    max_w = app.winfo_screenwidth() - 80
    max_h = app.winfo_screenheight() - 100
    app.geometry(f"{min(int(1080 * factor), max_w)}x{min(int(760 * factor), max_h)}")
    app.minsize(min(int(940 * factor), max_w), min(int(640 * factor), max_h))


def clamp_geometry(geo, screen_w, screen_h, min_w=900, min_h=600):
    """把记住的 "宽x高+x+y" 收进当前屏幕；格式不对返回 None。"""
    import re
    match = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", str(geo or ""))
    if not match:
        return None
    w, h, x, y = (int(v) for v in match.groups())
    w = max(min(w, screen_w - 40), min(min_w, screen_w - 40))
    h = max(min(h, screen_h - 60), min(min_h, screen_h - 60))
    x = max(0, min(x, screen_w - w))
    y = max(0, min(y, screen_h - h))
    return f"{w}x{h}+{x}+{y}"


def _restore_window(app):
    """按上次的大小和位置打开；超出当前屏幕就收回来，别开到屏幕外面。"""
    geo = clamp_geometry(app_state.get_window(), app.winfo_screenwidth(),
                         app.winfo_screenheight())
    if geo:
        app.geometry(geo)


def run():
    _enable_dpi_awareness()
    app_state.load_state()          # 上次选的配色、每日目标，打开就生效
    app = App()
    _scale_for_dpi(app)
    _restore_window(app)
    app.mainloop()


if __name__ == "__main__":
    run()

