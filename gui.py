# -*- coding: utf-8 -*-
"""
gui.py —— 图形界面版本（tkinter，Python 自带，不需要额外安装）

和命令行的 main.py 用的是同一套 db / search / srs / file_parser，
只是把交互从「敲数字」换成了「点按钮」。两个入口可以混着用，数据是同一份。

运行：
    python gui.py
"""

import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path

import config
import bulk_import
import db
import demo_data
import export
import file_parser
import grading
import linker
import mathcheck
import outline
import paper
import questions
import search
from console import normalize_answer
from dialogs import (
    AddExerciseDialog, EditPointDialog, PaperDialog, PaperWindow,
    WrongBookWindow,
)
from flows import _save_points, page_text
from main import guess_title
from ui_widgets import (
    BG, BLUE, BORDER, CARD, FONT, FONT_BIG, FONT_HUGE, FONT_SMALL, FONT_TITLE,
    GREEN, INK, MUTED, ORANGE, RED, SOFT, SUPPORTED, apply_theme, hline,
    read_only_text, scroll_pair, set_text,
)



# ================================================================ 小工具


# ================================================================ 主窗口
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("课程复习助手 · 图形版")
        self.geometry("1180x800")
        self.minsize(980, 660)
        self.configure(bg=BG)
        apply_theme(self)
        db.init_db()

        self.books = []
        self.book = None

        self._build_header()
        self._build_body()
        self.reload_books()
        self._bind_keys()

    # ------------------------------------------------ 顶部：教材切换
    def _build_header(self):
        bar = tk.Frame(self, bg=BLUE)
        bar.pack(fill="x")
        tk.Label(bar, text="课程复习助手", bg=BLUE, fg="white",
                 font=("Microsoft YaHei UI", 15, "bold")).pack(side="left", padx=24, pady=14)
        tk.Label(bar, text="本地知识库 · 间隔重复 · 离线可用", bg=BLUE, fg="#bcd7f0",
                 font=FONT_SMALL).pack(side="left", padx=(0, 10), pady=(6, 0))

        self.book_var = tk.StringVar()
        self.book_box = ttk.Combobox(bar, textvariable=self.book_var,
                                     state="readonly", width=38, font=FONT)
        self.book_box.pack(side="right", padx=(8, 22), pady=14)
        self.book_box.bind("<<ComboboxSelected>>", self._on_book_change)
        tk.Label(bar, text="当前教材", bg=BLUE, fg="#d6e6f7", font=FONT).pack(side="right")

    def _build_body(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=14, pady=(6, 10))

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
        labels = [f"[{row['book_code']}] {row['book_name']}" for row in self.books]
        self.book_box.configure(values=labels)

        if not self.books:
            self.book = None
            self.book_var.set("（还没有教材）")
            self.refresh_all()
            return

        index = 0
        want = select or (self.book["book_code"] if self.book else None)
        for i, row in enumerate(self.books):
            if row["book_code"] == want:
                index = i
                break
        self.book_box.current(index)
        self.book = self.books[index]
        self.refresh_all()

    def _on_book_change(self, _event=None):
        index = self.book_box.current()
        if 0 <= index < len(self.books):
            self.book = self.books[index]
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


# ================================================================ 今日复习
class ReviewTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.queue = []
        self.index = 0
        self._book_id = None
        self.staying = False        # True 表示这张已经记过分、停在答案上等翻页
        self.last_undo = None       # 上一次打分的旧调度，用于「撤销上一次」

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=24, pady=(16, 2))
        self.stat_label = tk.Label(head, text="", font=("Microsoft YaHei UI", 14, "bold"),
                                   bg=BG, fg=INK, anchor="w")
        self.stat_label.pack(side="left")

        ttk.Button(head, text="重新抽取", style="Ghost.TButton",
                   command=self.refresh).pack(side="right")
        self.undo_btn = ttk.Button(head, text="撤销上一次", style="Ghost.TButton",
                                   command=self.undo)
        self.undo_btn.pack(side="right", padx=(0, 8))
        self.undo_btn.state(["disabled"])
        self.progress = ttk.Progressbar(head, length=240, mode="determinate",
                                        style="Thin.Horizontal.TProgressbar")
        self.progress.pack(side="right", padx=(0, 8))
        # 进度条空的时候只有一条灰槽，看不出是进度，所以右边补个数字
        self.progress_text = tk.Label(head, text="", bg=BG, fg=MUTED, font=FONT_SMALL)
        self.progress_text.pack(side="right")

        card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=24, pady=(10, 18))

        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=28, pady=(22, 18))

        self.meta_label = tk.Label(inner, text="", fg=MUTED, bg=CARD, font=FONT_SMALL, anchor="w")
        self.meta_label.pack(fill="x")

        # 题型标签：做成一个小色块，别和正文挤在一起
        tag_row = tk.Frame(inner, bg=CARD)
        tag_row.pack(fill="x", pady=(8, 0))
        self.tag_label = tk.Label(tag_row, text="", fg=BLUE, bg="#eaf2fb", font=FONT_SMALL,
                                  padx=9, pady=3, anchor="w")
        self.tag_label.pack(side="left")

        self.prompt_label = tk.Label(inner, text="", font=FONT_HUGE, bg=CARD, fg=INK,
                                     wraplength=900, justify="left", anchor="w")
        self.prompt_label.pack(fill="x", pady=(12, 16))

        tk.Frame(inner, height=1, bg=BORDER).pack(fill="x", pady=(0, 14))

        tk.Label(inner, text="答案", fg=MUTED, bg=CARD, font=FONT_SMALL,
                 anchor="w").pack(fill="x", pady=(0, 4))
        answer_wrap = tk.Frame(inner, bg=CARD)
        answer_wrap.pack(fill="both", expand=True)
        self.answer = read_only_text(answer_wrap, height=9, bg="#f7f9fb")
        self.answer.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.answer.pack(side="left", fill="both", expand=True)
        scroll_pair(answer_wrap, self.answer, bg="#f7f9fb")

        buttons = tk.Frame(inner, bg=CARD)
        buttons.pack(fill="x", pady=(18, 0))

        self.reveal_btn = ttk.Button(buttons, text="显示答案（空格）", style="Primary.TButton",
                                     command=self.on_space)
        self.reveal_btn.pack(side="left")

        # 想不起来：直接展开答案，并且当场记成「忘了」，不用再点一次
        self.forgot_btn = ttk.Button(buttons, text="想不起来", style="Ghost.TButton",
                                     command=self.cant_recall)
        self.forgot_btn.pack(side="left", padx=(10, 0))

        self.grade_buttons = []
        for text, grade, style_name in (("忘了 1", 1, "Grade1.TButton"),
                                        ("模糊 2", 2, "Grade2.TButton"),
                                        ("记得 3", 3, "Grade3.TButton")):
            button = ttk.Button(buttons, text=text, style=style_name,
                                command=lambda g=grade: self.grade(g))
            button.pack(side="left", padx=(10, 0))
            button.state(["disabled"])
            self.grade_buttons.append(button)

        self.skip_btn = ttk.Button(buttons, text="跳过这条", style="Ghost.TButton", command=self.skip)
        self.skip_btn.pack(side="right")

        self.note_label = tk.Label(inner, text="", fg=MUTED, bg=CARD, font=FONT_SMALL, anchor="w")
        self.note_label.pack(fill="x", pady=(12, 0))

    # ------------------------------------------------
    def refresh(self):
        book = self.app.book
        if not book:
            self._empty("还没有教材。\n先去「资料导入」页点「导入演示数据」，或者新建一门课。")
            self._book_id = None
            return

        # 切到别的页签再切回来时，不要把这一轮复习的进度重置掉
        same_book = self._book_id == book["id"]
        self._book_id = book["id"]
        self.last_undo = None
        self.undo_btn.state(["disabled"])
        self._update_stat()
        if same_book and self.queue and self.index < len(self.queue):
            return

        limit = int(getattr(config, "REVIEW_LIMIT", 30) or 30)
        self.queue = list(db.due_points(book["id"], limit=limit))
        self.index = 0
        self._show()

    def _update_stat(self):
        book = self.app.book
        if not book:
            return
        due = db.count_due(book["id"])
        done = db.reviewed_today(book["id"])
        self.stat_label.configure(text=f"今日待复习 {due} 条　·　已复习 {done} 条")
        total = due + done
        self.progress.configure(maximum=max(1, total), value=done)
        self.progress_text.configure(text=f"{done} / {total}")

    def _enable_grades(self, enabled):
        """三档反馈按钮：没看答案前是灰的，看过答案才点亮。"""
        for button in self.grade_buttons:
            if enabled:
                button.state(["!disabled"])
            else:
                button.state(["disabled"])

    def _empty(self, message):
        self.queue = []
        self.index = 0
        self.staying = False
        self.note_label.configure(text="")
        self.meta_label.configure(text="")
        self.tag_label.configure(text="")
        self.prompt_label.configure(text=message)
        self._set_reveal_button("显示答案（空格）")
        set_text(self.answer, "")
        self.reveal_btn.configure(state="disabled")
        self.forgot_btn.configure(state="disabled")
        self._enable_grades(False)

    def _set_reveal_button(self, text):
        self.reveal_btn.configure(text=text)

    def _card_of(self, kp):
        """卡片正面：优先用库里存过的问句，没有就按正文现算。"""
        stored = (kp["question"] if "question" in kp.keys() else "") or ""
        return stored or questions.question_of(kp["content"])

    def _show(self):
        self.staying = False
        if not self.queue:
            self._empty("今天没有要复习的了。\n可以去「习题练习」做几道题，错的会自动回流到明天。")
            return
        if self.index >= len(self.queue):
            self._empty(f"这一轮 {len(self.queue)} 张卡片都过完了。\n"
                        "想再来一遍就点右上角「重新抽取」。")
            return

        kp = self.queue[self.index]
        self.meta_label.configure(
            text=f"第 {self.index + 1} / {len(self.queue)} 张　　"
                 f"{kp['chapter'] or '未分章'}　·　{page_text(kp)}"
        )
        self.tag_label.configure(text=f"{questions.tag_of(kp['content'])}题　·　空格看答案，1 / 2 / 3 打分")
        self.prompt_label.configure(text=self._card_of(kp))
        set_text(self.answer, "（先自己在心里或纸上答一遍，再按空格看原文）")
        # 还没看答案，记不得就先别打分
        self._set_reveal_button("显示答案（空格）")
        self.reveal_btn.configure(state="normal")
        self.forgot_btn.configure(state="normal")
        self._enable_grades(False)

    def _fill_answer(self, kp):
        set_text(self.answer, kp["content"] + "\n\n—— " + page_text(kp))

    def reveal(self):
        kp = self.current()
        if kp is None:
            return
        self._fill_answer(kp)
        self.reveal_btn.configure(state="disabled")
        self._enable_grades(True)
        self.forgot_btn.configure(state="disabled")

    def on_space(self):
        """空格：没看答案就看答案，看了答案（停留在某张上）就翻下一条。"""
        if self.staying:
            self.advance()
        else:
            self.reveal()

    def cant_recall(self):
        """想不起来：展开答案，并且当场记成「忘了」，这张会明天再来一次。"""
        kp = self.current()
        if kp is None:
            return
        self._fill_answer(kp)
        self.grade(1, stay=True)

    def current(self):
        if self.queue and self.index < len(self.queue):
            return self.queue[self.index]
        return None

    def advance(self):
        self.staying = False
        self._show()

    def grade(self, value, stay=False):
        kp = self.current()
        if kp is None:
            return
        # 打分前先留一份旧调度，手滑点错档位还能退回去
        self.last_undo = {
            "kp_id": kp["id"], "ease": kp["ease"],
            "interval_days": kp["interval_days"], "reps": kp["reps"],
            "due_date": kp["due_date"], "last_review": kp["last_review"],
            "index": self.index,
        }
        self.undo_btn.state(["!disabled"])
        result = db.apply_review(kp["id"], value)
        self.index += 1
        self._update_stat()

        from srs import describe
        label = {1: "忘了", 2: "模糊", 3: "记得"}.get(value, "")
        note = f"刚标记为「{label}」"
        if result:
            interval, _ease, _due = result
            note += f"，「{questions.topic_of(kp['content'])}」下次复习：{describe(interval)}"

        if stay:
            # 停在答案上，让人对着原文看完再翻页
            self.staying = True
            self._fill_answer(kp)
            self._set_reveal_button("下一条 ▶（空格）")
            self.reveal_btn.configure(state="normal")
            self.forgot_btn.configure(state="disabled")
            self._enable_grades(False)
            self.note_label.configure(text=note + "　看完点「下一条」")
            return

        self._show()
        self.note_label.configure(text=note)

    def skip(self):
        if not self.queue:
            return
        if self.staying:          # 已经记过分了，这里只是翻页
            self.advance()
            return
        self.index += 1
        self._show()

    def undo(self):
        """把刚才那一档反馈退回去：间隔、ease、次数、到期日都还原。"""
        snapshot = self.last_undo
        if not snapshot:
            return
        db.revert_review(snapshot["kp_id"], snapshot["ease"],
                         snapshot["interval_days"], snapshot["reps"],
                         snapshot["due_date"], snapshot["last_review"])
        self.last_undo = None
        self.undo_btn.state(["disabled"])
        self.index = snapshot["index"]
        self.staying = False
        self._update_stat()
        self._show()
        self.note_label.configure(text="已撤销上一条的评分，这张重新作答")


# ================================================================ 知识点检索
class SearchTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.results = []
        self._book_id = None

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=24, pady=(16, 4))
        tk.Label(top, text="关键词", font=FONT, bg=BG, fg=INK).pack(side="left")
        self.entry = ttk.Entry(top, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 10), ipady=2)
        self.entry.bind("<Return>", lambda e: self.do_search())
        ttk.Button(top, text="搜索", style="Primary.TButton",
                   command=self.do_search).pack(side="left")

        tk.Label(self, text="也可以像课件原话那样搜，比如「循环队列」「时间复杂度」「稳定性」",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(anchor="w", padx=26, pady=(0, 8))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(4, 18))

        left = tk.Frame(body, width=330, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.listbox = tk.Listbox(left, font=FONT, activestyle="none",
                                  exportselection=False, relief="flat", bd=0,
                                  bg=CARD, fg=INK, selectbackground="#e3edfa",
                                  selectforeground=INK, highlightthickness=0)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scroll_pair(left, self.listbox, bg=CARD)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        right = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))

        detail_wrap = tk.Frame(right, bg=CARD)
        detail_wrap.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        self.detail = read_only_text(detail_wrap, height=14, bg="#f7f9fb")
        self.detail.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.detail.pack(side="left", fill="both", expand=True)
        scroll_pair(detail_wrap, self.detail, bg="#f7f9fb")

        actions = tk.Frame(right, bg=CARD)
        actions.pack(fill="x", padx=14, pady=(0, 14))
        ttk.Button(actions, text="加入今日复习", style="Primary.TButton",
                   command=self.add_to_review).pack(side="left")
        ttk.Button(actions, text="编辑这条", style="Ghost.TButton",
                   command=self.edit_current).pack(side="left", padx=8)
        ttk.Button(actions, text="标记/取消重点", style="Ghost.TButton",
                   command=self.toggle_key).pack(side="left")
        ttk.Button(actions, text="删除这条", style="Ghost.TButton",
                   command=self.delete_current).pack(side="left", padx=8)
        self.hint = tk.Label(actions, text="", fg=MUTED, bg=CARD, font=FONT_SMALL)
        self.hint.pack(side="left", padx=8)

    def refresh(self):
        """切页签时如果教材没变，就保留上一次的检索结果，别清空。"""
        book = self.app.book
        current = book["id"] if book else None
        if current == self._book_id:
            return
        self._book_id = current
        self.listbox.delete(0, "end")
        set_text(self.detail, "左边会列出命中的知识点，右边是原文和出处。\n\n"
                              "在上面的框里输关键词（比如「顺序表」「时间复杂度」），回车就能搜；"
                              "搜到的内容可以一键加入今日复习。")
        self.results = []
        self.hint.configure(text="")

    def _current(self):
        selection = self.listbox.curselection()
        if not selection:
            return None
        index = selection[0]
        if index >= len(self.results):
            return None
        return self.results[index][2]

    def do_search(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        query = self.entry.get().strip()
        if not query:
            return

        rows = db.list_knowledge(book["id"])
        self.results = search.search(rows, query, top_k=config.SEARCH_TOP_K)
        self.listbox.delete(0, "end")

        if not self.results:
            set_text(self.detail, f"没有找到和「{query}」相关的内容。\n\n"
                                  "建议换个更短的词，或者确认这部分内容已经导入。")
            self.hint.configure(text="")
            return

        for index, (score, coverage, kp) in enumerate(self.results, start=1):
            mark = "★" if kp["is_key"] else " "
            text = kp["content"].replace("\n", " ")
            self.listbox.insert("end", f"{mark} {index}. {score:4.0f}分　{text[:15]}")

        self.listbox.selection_set(0)
        self._on_select()
        self.hint.configure(text=f"共 {len(self.results)} 条")

    def _on_select(self, _event=None):
        kp = self._current()
        if not kp:
            return
        head = (f"章节：{kp['chapter'] or '未分章'}\n"
                f"来源：{page_text(kp)}\n"
                f"标记：{'重点' if kp['is_key'] else '普通'}\n")
        if kp["reps"]:
            head += f"复习：连对 {kp['reps']} 次，间隔 {kp['interval_days']} 天\n"
        query = self.entry.get().strip()
        body = search.highlight(kp["content"], query)
        set_text(self.detail, head + "\n" + body)

    def add_to_review(self):
        kp = self._current()
        if not kp:
            messagebox.showinfo("提示", "先在左边选中一条结果。")
            return
        db.push_back(kp["id"], days=0)
        messagebox.showinfo("已加入", f"「{guess_title(kp['content'])}」已加入今日复习队列。")

    def toggle_key(self):
        kp = self._current()
        if not kp:
            messagebox.showinfo("提示", "先在左边选中一条结果。")
            return
        db.set_key(kp["id"], 0 if kp["is_key"] else 1)
        self.do_search()

    def edit_current(self):
        """改章节或正文。机器切出来的东西总有瑕疵，得能手动修。"""
        kp = self._current()
        if not kp:
            messagebox.showinfo("提示", "先在左边选中一条结果。")
            return
        EditPointDialog(self, self.app, kp, on_saved=self.do_search)

    def delete_current(self):
        """删掉选中的这一条。误导入、重复导入的残渣靠它清理。"""
        kp = self._current()
        if not kp:
            messagebox.showinfo("提示", "先在左边选中一条结果。")
            return
        preview = kp["content"].replace("\n", " ")[:60]
        if not messagebox.askyesno("删除这一条？",
                                   f"{preview}…\n\n删除后不可恢复。",
                                   parent=self):
            return
        db.delete_knowledge(kp["id"])
        self.do_search()
        self.hint.configure(text="已删除 1 条")


# ================================================================ 资料导入
class ImportTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app

        tk.Label(self, text="把老师的课件导进来，程序会按章节切成一条条知识点。",
                 font=("Microsoft YaHei UI", 14, "bold"), bg=BG, fg=INK).pack(anchor="w", padx=24, pady=(16, 2))
        tk.Label(self, text="支持 txt / md / pdf / pptx；扫描版 PDF 和旧版 .ppt 读不出文字。",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(anchor="w", padx=26)

        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", padx=24, pady=12)
        ttk.Button(actions, text="选择文件…", style="Primary.TButton",
                   command=self.pick_file).pack(side="left")
        ttk.Button(actions, text="选择文件夹…", style="Ghost.TButton",
                   command=self.pick_folder).pack(side="left", padx=8)
        ttk.Button(actions, text="新建教材…", style="Ghost.TButton",
                   command=self.new_book).pack(side="left")
        ttk.Button(actions, text="清理重复条目", style="Ghost.TButton",
                   command=self.dedupe).pack(side="left", padx=8)
        ttk.Button(actions, text="导入演示数据", style="Ghost.TButton",
                   command=self.load_demo).pack(side="right")

        data_bar = tk.Frame(self, bg=BG)
        data_bar.pack(fill="x", padx=24, pady=(0, 10))
        tk.Label(data_bar, text="数据：", fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left")
        ttk.Button(data_bar, text="导出备份…", style="Ghost.TButton",
                   command=self.backup).pack(side="left", padx=4)
        ttk.Button(data_bar, text="从备份恢复…", style="Ghost.TButton",
                   command=self.restore).pack(side="left", padx=4)
        ttk.Button(data_bar, text="导出 Anki 卡片…", style="Ghost.TButton",
                   command=self.export_anki).pack(side="left", padx=4)

        log_card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        log_card.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        log_wrap = tk.Frame(log_card, bg=CARD)
        log_wrap.pack(fill="both", expand=True, padx=14, pady=14)
        self.log = read_only_text(log_wrap, height=15, bg="#f7f9fb")
        self.log.configure(padx=14, pady=12)
        self.log.pack(side="left", fill="both", expand=True)
        scroll_pair(log_wrap, self.log, bg="#f7f9fb")
        self._log_started = False
        set_text(self.log, "导入日志会显示在这里：读了哪几页、切出几条知识点、"
                           "哪一页没读到文字。\n\n"
                           "先点「选择文件…」或「导入演示数据」试试。")

    def refresh(self):
        if not self.app.book and not self.app.books:
            self._log("当前还没有教材。可以先点右上角「导入演示数据」，或者点「新建教材…」。"
                      )

    def _log(self, message):
        self.log.configure(state="normal")
        if not self._log_started:
            self.log.delete("1.0", "end")     # 第一行日志进来时，把占位说明清掉
            self._log_started = True
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ------------------------------------------------
    def pick_file(self):
        path = filedialog.askopenfilename(
            title="选择课件",
            filetypes=[("课件文件", "*.txt *.md *.pdf *.pptx"), ("所有文件", "*.*")],
        )
        if path:
            self._import([Path(path)])

    def pick_folder(self):
        folder = filedialog.askdirectory(title="选择包含课件的文件夹")
        if not folder:
            return
        paths = [p for p in sorted(Path(folder).iterdir())
                 if p.suffix.lower() in SUPPORTED]
        if not paths:
            self._log(f"{folder} 里没有找到支持的文件。")
            return
        self._import(paths)

    def _import(self, paths):
        book = self.app.book
        if not book:
            messagebox.showwarning("先选教材", "请在「资料导入」页新建教材，或导入演示数据。")
            return

        total = 0
        skipped_total = 0
        for path in paths:
            self._log(f"正在解析 {path.name} …")
            self.update()
            text, message = file_parser.extract_any(path)
            if not text:
                self._log(f"  ✗ {message}")
                continue
            points = file_parser.split_points(text)
            count, skipped = _save_points(book, points, path.name)
            total += count
            skipped_total += skipped
            note = f"，跳过 {skipped} 条重复" if skipped else ""
            self._log(f"  ✓ {message}，切出 {len(points)} 条知识点，入库 {count} 条{note}")
            coverage = file_parser.describe_coverage(file_parser.page_coverage(text, points))
            if coverage:
                self._log(f"    覆盖率检查：{coverage}")

        if total or skipped_total:
            summary = f"—— 完成，本次共新增 {total} 条"
            if skipped_total:
                summary += f"，跳过 {skipped_total} 条和已有内容完全相同的条目"
            self._log(summary + "。")
            self.app.refresh_all()
        else:
            self._log("—— 没有新增内容。")

    def new_book(self):
        code = simpledialog.askstring("新建教材", "教材编号，例如 CS-002：", parent=self)
        if not code:
            return
        name = simpledialog.askstring("新建教材", "教材名称：", parent=self)
        if not name:
            return
        if db.add_textbook(code, name):
            self._log(f"已新建教材 [{code}] 《{name}》，记得在顶部切换过去。")
            self.app.reload_books(select=code.strip())
        else:
            messagebox.showwarning("已存在", f"编号 {code} 已经被占用了。")

    def dedupe(self):
        """清理以前重复导入留下的副本。"""
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先选择教材。")
            return
        removed = db.dedupe_knowledge(book["id"])
        if removed:
            self._log(f"已清理 {removed} 条重复知识点，保留的是最早那条（复习进度也保留）。")
            self.app.refresh_all()
        else:
            self._log("检查完了，没有重复条目。")

    # ------------------------------------------------ 备份与导出
    def backup(self):
        path = filedialog.asksaveasfilename(
            title="把备份存到哪",
            initialfile=export.default_backup_name(),
            defaultextension=".json",
            filetypes=[("备份文件", "*.json")],
        )
        if not path:
            return
        try:
            saved, counts = export.write_backup(path)
        except Exception as exc:
            self._log(f"✗ 备份失败：{exc}")
            return
        detail = "　".join(f"{name} {count}" for name, count in counts.items())
        self._log(f"✓ 已备份到 {saved}（{detail}）")

    def restore(self):
        path = filedialog.askopenfilename(
            title="选择备份文件", filetypes=[("备份文件", "*.json"), ("所有文件", "*.*")]
        )
        if not path:
            return
        if not messagebox.askyesno("恢复备份",
                                   "会作为「副本」导入，不影响现在的书。继续吗？",
                                   parent=self):
            return
        try:
            books = export.restore(path)
        except Exception as exc:
            self._log(f"✗ 恢复失败：{exc}")
            return
        if not books:
            self._log("这个备份里没有可恢复的教材。")
            return
        for code, name, kp, ex in books:
            self._log(f"✓ 已恢复 [{code}] 《{name}》　知识点 {kp} 条　习题 {ex} 道")
        self.app.reload_books(select=books[0][0])

    def export_anki(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先选择教材。")
            return
        path = filedialog.asksaveasfilename(
            title="导出 Anki 卡片",
            initialfile=export.default_anki_name(book["book_code"]),
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt")],
        )
        if not path:
            return
        saved, count = export.write_anki(path, book["id"])
        if not saved:
            self._log("这本书还没有知识点，导不出卡片。")
            return
        self._log(f"✓ 已导出 {count} 张卡片到 {saved}")
        self._log("　  Anki 里选「文件 → 导入」，分隔符选制表符，第一列正面、第二列背面。")

    def load_demo(self):
        _book, message = demo_data.load_demo(force=True)
        self._log(message)
        self.app.reload_books(select="DS-001")


# ================================================================ 习题练习
class QuizTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.questions = []
        self.position = 0
        self.correct = 0
        self.current = None
        self.mode = "idle"        # idle / answering / judging / done

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=24, pady=(16, 4))
        tk.Label(top, text="章节", font=FONT, bg=BG, fg=INK).pack(side="left")
        self.chapter_box = ttk.Combobox(top, state="readonly", width=18, font=FONT)
        self.chapter_box.pack(side="left", padx=8)
        tk.Label(top, text="题数", font=FONT, bg=BG, fg=INK).pack(side="left", padx=(10, 0))
        self.size_box = ttk.Spinbox(top, from_=1, to=50, width=4, font=FONT)
        self.size_box.set(str(config.QUIZ_SIZE))
        self.size_box.pack(side="left", padx=8)
        ttk.Button(top, text="开始自测", style="Primary.TButton",
                   command=self.start).pack(side="left", padx=4)
        ttk.Button(top, text="出模拟卷…", style="Ghost.TButton",
                   command=self.open_paper).pack(side="left")
        self.progress_label = tk.Label(top, text="", fg=MUTED, bg=BG, font=FONT)
        self.progress_label.pack(side="right")

        tools = tk.Frame(self, bg=BG)
        tools.pack(fill="x", padx=24, pady=(0, 4))
        ttk.Button(tools, text="录入习题…", style="Ghost.TButton",
                   command=self.add_exercise).pack(side="left")
        ttk.Button(tools, text="批量导入…", style="Ghost.TButton",
                   command=self.bulk_import).pack(side="left", padx=8)
        ttk.Button(tools, text="模板", style="Ghost.TButton",
                   command=self.save_template).pack(side="left")
        ttk.Button(tools, text="错题本…", style="Ghost.TButton",
                   command=self.open_wrong_book).pack(side="left", padx=8)
        tk.Label(tools, text="题库不够时在这里补录；做错的题会进错题本。",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left", padx=6)

        card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=24, pady=(8, 18))

        self.question_label = tk.Label(card, text="选好章节和题数，点「开始自测」。",
                                       font=("Microsoft YaHei UI", 15), bg=CARD, fg=INK,
                                       wraplength=900, justify="left", anchor="w")
        self.question_label.pack(fill="x", padx=26, pady=(22, 10))

        self.options_frame = tk.Frame(card, bg=CARD)
        self.options_frame.pack(fill="x", padx=26)

        answer_row = tk.Frame(card, bg=CARD)
        answer_row.pack(fill="x", padx=26, pady=(6, 10))
        tk.Label(answer_row, text="你的答案", font=FONT, bg=CARD, fg=INK).pack(side="left")
        self.answer_entry = ttk.Entry(answer_row, font=FONT)
        self.answer_entry.pack(side="left", fill="x", expand=True, padx=(8, 10), ipady=2)
        self.answer_entry.bind("<Return>", lambda e: self.submit())
        self.submit_btn = ttk.Button(answer_row, text="提交", style="Primary.TButton",
                                     command=self.submit)
        self.submit_btn.pack(side="left")

        self.judge_frame = tk.Frame(card, bg=CARD)
        self.judge_frame.pack(fill="x", padx=26)

        tk.Frame(card, height=1, bg=BORDER).pack(fill="x", padx=26, pady=(6, 12))

        tk.Label(card, text="批改", fg=MUTED, bg=CARD, font=FONT_SMALL,
                 anchor="w").pack(fill="x", padx=26)
        feedback_wrap = tk.Frame(card, bg=CARD)
        feedback_wrap.pack(fill="both", expand=True, padx=26, pady=(4, 20))
        self.feedback = read_only_text(feedback_wrap, height=11, bg="#f7f9fb")
        self.feedback.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.feedback.pack(side="left", fill="both", expand=True)
        scroll_pair(feedback_wrap, self.feedback, bg="#f7f9fb")
        self._set_feedback("开始自测后，这里会显示批改：命中了哪几个要点、"
                           "漏了哪几个词、这一题得几分。")

    def refresh(self):
        book = self.app.book
        keep = self.chapter_box.get()
        values = ["全部章节"]
        if book:
            # 只列有题的章节：有知识点但没录题的那一章，选了也做不了，干脆不出现
            values += [row["chapter"] or "未分章" for row in db.exercise_chapters(book["id"])]
        self.chapter_box.configure(values=values)
        if keep in values:
            self.chapter_box.set(keep)      # 切页签回来时保留原来的选择
        else:
            self.chapter_box.current(0)

    # ------------------------------------------------
    def _set_feedback(self, text):
        set_text(self.feedback, text)

    def _clear_options(self):
        for child in self.options_frame.winfo_children():
            child.destroy()
        for child in self.judge_frame.winfo_children():
            child.destroy()

    def open_paper(self):
        """按题型占比出一套模拟卷。"""
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        if db.count_exercises(book["id"]) == 0:
            messagebox.showinfo("题库是空的",
                                "演示数据里自带了 17 道题，可以先点「资料导入」→「导入演示数据」。")
            return
        PaperDialog(self, self.app)

    def add_exercise(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        AddExerciseDialog(self, self.app)

    def save_template(self):
        """把题库模板存到 data/ 下，用户填完再用「批量导入」读回来。"""
        target = Path(__file__).resolve().parent / "data" / "题库模板.csv"
        target.parent.mkdir(parents=True, exist_ok=True)
        # Excel 直接双击打开时靠 BOM 认出 UTF-8，中文才不会乱码
        target.write_text(bulk_import.template_csv(), encoding="utf-8-sig")
        messagebox.showinfo("模板已保存",
                            f"已存到：\n{target}\n\n"
                            "用 Excel 或 WPS 打开，照着三行示例往下填就行。"
                            "题型可以写「计算」，答案写算式（比如 1000+(6-1)*5）会按数值判分。")

    def bulk_import(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        path = filedialog.askopenfilename(
            title="选择题库表格（CSV 或从 Excel 复制的 txt）",
            filetypes=[("表格文件", "*.csv *.txt"), ("所有文件", "*.*")],
        )
        if not path:
            return

        items, errors = bulk_import.parse_file(path)
        for item in items:
            db.add_exercise(book["id"], item["question"], item["answer"],
                            chapter=item["chapter"], qtype=item["qtype"],
                            options=item["options"], explanation=item["explanation"])
        self.refresh()

        lines = [f"导入 {len(items)} 道题。"]
        if errors:
            lines.append(f"跳过 {len(errors)} 行：")
            for row_no, reason in errors[:6]:
                lines.append(f"　第 {row_no} 行：{reason}")
            if len(errors) > 6:
                lines.append(f"　……还有 {len(errors) - 6} 行，先修前几条再导一次。")
        if not items and not errors:
            lines.append("文件里没有数据行，先点「模板」拿一份示例。")
        messagebox.showinfo("批量导入", "\n".join(lines), parent=self)

    def open_wrong_book(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        WrongBookWindow(self.app, self)

    def start(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        total = db.count_exercises(book["id"])
        if total == 0:
            messagebox.showinfo("题库是空的",
                                "演示数据里自带了 17 道题，可以先点「资料导入」→「导入演示数据」。\n"
                                "也可以在命令行版里录入自己的题目。")
            return

        chapter = self.chapter_box.get()
        chapter = None if chapter in ("", "全部章节") else chapter
        available = db.count_exercises(book["id"], chapter)
        if available == 0:
            messagebox.showinfo("这个范围没有题",
                                "这一章还没有录题。换一个章节，或者到「资料导入」补充课件后再录题。")
            return
        try:
            size = max(1, int(self.size_box.get()))
        except ValueError:
            size = config.QUIZ_SIZE
        size = min(size, available)

        self.questions = list(db.random_exercises(book["id"], limit=size, chapter=chapter))
        self.position = 0
        self.correct = 0
        self.wrong = 0
        self._show_question()

    def _show_question(self):
        self._clear_options()
        self.answer_entry.delete(0, "end")

        if self.position >= len(self.questions):
            self.mode = "done"
            self.progress_label.configure(text="")
            self.question_label.configure(text="这一轮做完了。")
            wrong = getattr(self, "wrong", 0)
            summary = (f"本次得分：{self.correct}/{len(self.questions)}　"
                       f"正确率 {self.correct / max(1, len(self.questions)) * 100:.0f}%")
            if wrong:
                summary += "\n\n错题对应的原文已经放回明天的复习队列，明天会自动出现。"
            else:
                summary += "\n\n全对，没有错题需要回流。"
            self._set_feedback(summary)
            self.submit_btn.configure(state="disabled")
            self.app.tab_stats.refresh()
            return

        self.current = self.questions[self.position]
        self.mode = "answering"
        self.submit_btn.configure(state="normal")
        self.progress_label.configure(text=f"第 {self.position + 1} / {len(self.questions)} 题")

        question = self.current
        head = f"[{question['chapter'] or '未分章'}]　{question['qtype']}\n\n{question['question']}"
        self.question_label.configure(text=head)

        if question["qtype"] == "选择" and question["options"]:
            for line in question["options"].replace("；", "\n").splitlines():
                if line.strip():
                    tk.Label(self.options_frame, text=line.strip(), font=FONT,
                             bg=CARD, anchor="w").pack(fill="x")

        self._set_feedback("写完答案点「提交」，这里会显示批改：命中了哪些要点、漏了什么、得几分。")

    def submit(self):
        if self.mode not in ("answering",) or not self.current:
            return
        question = self.current
        typed = self.answer_entry.get().strip()

        if question["qtype"] in ("简答", "论述", "问答"):
            self.mode = "judging"
            self.submit_btn.configure(state="disabled")
            result = grading.grade(typed, question["answer"])
            self._set_feedback(
                f"参考答案：{question['answer']}\n"
                + (f"解析：{question['explanation']}\n" if question["explanation"] else "")
                + "\n" + grading.describe(result)
            )
            self._judge_buttons(bool(result["correct"]))
            return

        if question["qtype"] == "计算":
            self.mode = "judging"
            self.submit_btn.configure(state="disabled")
            result = mathcheck.compare(question["answer"], typed)
            self._set_feedback(
                f"参考答案：{question['answer']}\n"
                + (f"解析：{question['explanation']}\n" if question["explanation"] else "")
                + "\n" + mathcheck.describe(result)
            )
            self._judge_buttons(bool(result["ok"]))
            return

        ok = normalize_answer(typed) == normalize_answer(question["answer"])
        self._finish(ok)

    def _judge_buttons(self, accept):
        """简答和计算题都需要人来拍板，按钮长得一样，抽出来一份。"""
        for child in self.judge_frame.winfo_children():
            child.destroy()
        tip = "采纳参考判分（%s）" % ("对" if accept else "错")
        ttk.Button(self.judge_frame, text=tip, style="Primary.TButton",
                   command=lambda: self.judge(accept)).pack(side="left", pady=4)
        ttk.Button(self.judge_frame, text="改判：对", style="Ghost.TButton",
                   command=lambda: self.judge(True)).pack(side="left", padx=8, pady=4)
        ttk.Button(self.judge_frame, text="改判：错", style="Ghost.TButton",
                   command=lambda: self.judge(False)).pack(side="left", pady=4)

    def judge(self, ok):
        if self.mode != "judging":
            return
        self._finish(ok)

    def _finish(self, ok):
        question = self.current
        db.record_attempt(question["id"], self.answer_entry.get().strip(), 1 if ok else 0)
        if ok:
            self.correct += 1
        else:
            self.wrong += 1

        lines = ["✓ 答对了" if ok else f"✗ 答错了，正确答案：{question['answer']}"]
        if question["explanation"]:
            lines.append(f"解析：{question['explanation']}")
        if not ok:
            found = linker.push_question_back(self.app.book["id"], question)
            if found:
                names = "、".join(guess_title(kp["content"]) for _score, kp in found)
                lines.append(f"↺ 已把相关原文「{names}」放回明天的复习队列")
        self._set_feedback("\n".join(lines))

        self.mode = "judging"
        self.submit_btn.configure(state="disabled")
        for child in self.judge_frame.winfo_children():
            child.destroy()
        ttk.Button(self.judge_frame, text="下一题", style="Primary.TButton",
                   command=self._next).pack(side="left", pady=4)

    def _next(self):
        self.position += 1
        self._show_question()


# ================================================================ 模拟卷


# ================================================================ 复习重点
class FocusTab(ttk.Frame):
    """按章节看重点分布，导出成 Markdown 提纲。"""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.rows = []

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=24, pady=(16, 6))
        tk.Label(top, text="左边选一章，右边按重点分排好；也可以直接导出整份提纲。",
                 font=FONT, bg=BG, fg=INK).pack(side="left")
        ttk.Button(top, text="导出提纲…", style="Primary.TButton",
                   command=self.export).pack(side="right")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(4, 18))

        left = tk.Frame(body, width=520, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        columns = ("chapter", "total", "key", "chars")
        self.tree = ttk.Treeview(left, columns=columns, show="headings", height=12)
        for key, title, width in (
            ("chapter", "章节", 250),
            ("total", "知识点", 80),
            ("key", "标记重点", 90),
            ("chars", "字数", 70),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center" if key != "chapter" else "w")
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scroll_pair(left, self.tree, bg=CARD)
        self.tree.bind("<<TreeviewSelect>>", self._show)

        right = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        # 中文长句没有空格，按词换行会把整段挤到下一行，这里按字换行
        self.detail = read_only_text(right, height=14, wrap="char", bg="#f7f9fb")
        self.detail.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.detail.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=14)
        scroll_pair(right, self.detail, bg="#f7f9fb")

    def refresh(self):
        book = self.app.book
        for item in self.tree.get_children():
            self.tree.delete(item)
        if not book:
            set_text(self.detail, "还没有教材。")
            return

        self.rows, stat = outline.chapter_table(book["id"])
        if not stat:
            set_text(self.detail, "这本书还没有知识点，先到「资料导入」导课件。")
            return
        for chapter, item in stat.items():
            self.tree.insert("", "end", values=(chapter, item["total"],
                                                item["key"], item["chars"]))
        self.tree.selection_set(self.tree.get_children()[0])

    def _show(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        chapter = self.tree.item(selection[0], "values")[0]
        ranked = outline.chapter_points(self.app.book["id"], chapter)
        box = self.detail
        box.configure(state="normal")
        box.delete("1.0", "end")

        if not ranked:
            box.insert("end", "这一章没有内容。")
            box.configure(state="disabled")
            return

        # 用标签把「序号 / 正文 / 出处」分成三层，正文首行缩进对齐，不再是一坨
        box.tag_configure("head", font=("Microsoft YaHei UI", 14, "bold"),
                          foreground=INK, spacing3=4)
        box.tag_configure("sub", font=FONT_SMALL, foreground=MUTED, spacing3=14)
        box.tag_configure("num", font=("Microsoft YaHei UI", 11, "bold"), foreground=BLUE,
                          spacing1=10, spacing3=2)
        box.tag_configure("body", font=FONT, foreground=INK, lmargin2=44,
                          spacing1=10, spacing3=3)
        box.tag_configure("meta", font=FONT_SMALL, foreground=MUTED, lmargin1=44,
                          lmargin2=44, spacing3=4)
        box.configure(tabs=(44,))

        key_count = sum(1 for _s, _d, kp in ranked if kp["is_key"])
        box.insert("end", f"{chapter}\n", "head")
        box.insert("end", f"共 {len(ranked)} 条　·　标了重点 {key_count} 条　·　按重点分从高到低\n", "sub")

        for index, (score, signals, kp) in enumerate(ranked, start=1):
            box.insert("end", f"{index:02d}", "num")
            if kp["is_key"]:
                box.insert("end", " ★", "num")
            box.insert("end", "\t", "num")
            box.insert("end", " ".join(kp["content"].split()) + "\n", "body")

            facts = [f"重点分 {score}"]
            if kp["page_no"]:
                facts.append(f"第 {kp['page_no']} 页")
            if signals:
                facts.append("信号：" + "、".join(signals))
            box.insert("end", "　|　".join(facts) + "\n", "meta")

        box.configure(state="disabled")

    def export(self):
        book = self.app.book
        if not book:
            return
        text, _stat = outline.build_markdown(book)
        if not text:
            messagebox.showinfo("没有内容", "这本书还没有知识点。", parent=self)
            return
        data_dir = Path(__file__).resolve().parent / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self, title="导出复习提纲",
            initialdir=str(data_dir),
            initialfile=f"复习提纲_{book['book_code']}.md",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("文本文件", "*.txt")],
        )
        if not path:
            return
        Path(path).write_text(text, encoding="utf-8")
        messagebox.showinfo("已导出", f"已保存到：\n{path}\n\n可以直接拖进 Word 或笔记软件。",
                            parent=self)


# ================================================================ 学习统计
class StatsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=24, pady=(16, 4))
        self.summary = tk.Label(head, text="", font=("Microsoft YaHei UI", 14, "bold"),
                                bg=BG, fg=INK, anchor="w", justify="left")
        self.summary.pack(side="left")

        self.load_label = tk.Label(self, text="", fg=MUTED, bg=BG, font=FONT_SMALL,
                                   anchor="w", justify="left")
        self.load_label.pack(fill="x", padx=26)

        # 近 7 天复习量：一条小柱状图，比只看「已复习 N 条」更有感觉
        trend_card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        trend_card.pack(fill="x", padx=24, pady=(10, 0))
        tk.Label(trend_card, text="近 7 天复习量", fg=MUTED, bg=CARD,
                 font=FONT_SMALL).pack(anchor="w", padx=16, pady=(10, 0))
        self.trend = tk.Canvas(trend_card, height=104, bg=CARD, highlightthickness=0)
        self.trend.pack(fill="x", padx=10, pady=(2, 8))
        self.trend.bind("<Configure>", lambda _e: self._draw_trend())

        table_card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        table_card.pack(fill="both", expand=True, padx=24, pady=(12, 18))

        columns = ("chapter", "total", "correct", "rate")
        self.tree = ttk.Treeview(table_card, columns=columns, show="headings", height=12)
        for key, title, width in (
            ("chapter", "章节", 320),
            ("total", "做题数", 90),
            ("correct", "正确", 90),
            ("rate", "正确率", 100),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center" if key != "chapter" else "w")
        self.tree.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=14)
        scroll_pair(table_card, self.tree, bg=CARD)

    def refresh(self):
        book = self.app.book
        for row in self.tree.get_children():
            self.tree.delete(row)

        if not book:
            self.summary.configure(text="还没有教材。")
            self.load_label.configure(text="")
            return

        progress = db.progress(book["id"])
        total, correct = db.total_attempts(book["id"])
        rate = f"{correct / total * 100:.0f}%" if total else "—"
        self.summary.configure(
            text=f"知识点 {progress['total']} 条　已掌握 {progress['mastered']} 条　"
                 f"在学 {progress['learning']} 条　未开始 {progress['new']} 条\n"
                 f"累计做题 {total} 道，正确 {correct} 道，正确率 {rate}"
        )

        load = db.upcoming_load(book["id"], days=7)
        if load:
            text = "未来 7 天：" + "　".join(f"{row['due_date'][5:]} 要背 {row['c']} 条" for row in load)
        else:
            text = "未来 7 天没有排定的复习。"
        self.load_label.configure(text=text)

        for row in db.chapter_stats(book["id"]):
            total_q = row["total"] or 0
            right = row["correct"] or 0
            percent = f"{right / total_q * 100:.0f}%" if total_q else "—"
            self.tree.insert("", "end", values=(row["chapter"] or "未分章", total_q, right, percent))

        self._draw_trend()

    def _draw_trend(self):
        """用 Canvas 手画七根柱子，不引入任何画图库。"""
        canvas = self.trend
        canvas.delete("all")
        book = self.app.book
        width = max(canvas.winfo_width(), 400)
        height = int(canvas.cget("height"))
        if not book:
            canvas.create_text(width / 2, height / 2, text="还没有教材",
                               fill=MUTED, font=FONT_SMALL)
            return

        data = db.review_counts(7, book["id"])
        top = 16
        bottom = height - 22
        peak = max([count for _day, count in data] + [1])
        slot = width / len(data)
        bar_width = min(38, slot * 0.44)

        if not any(count for _day, count in data):
            canvas.create_text(width / 2, height / 2,
                               text="最近 7 天还没有复习记录，去「今日复习」刷几张卡片",
                               fill=MUTED, font=FONT_SMALL)
            return

        for index, (day, count) in enumerate(data):
            center = slot * (index + 0.5)
            bar_height = 0 if not count else max(6, (bottom - top) * count / peak)
            canvas.create_rectangle(center - bar_width / 2, bottom - bar_height,
                                    center + bar_width / 2, bottom,
                                    fill=BLUE if count else SOFT, outline="")
            if count:
                canvas.create_text(center, bottom - bar_height - 8, text=str(count),
                                   fill=INK, font=("Microsoft YaHei UI", 9, "bold"))
            canvas.create_text(center, bottom + 12, text=day[5:], fill=MUTED,
                               font=("Microsoft YaHei UI", 8))
        canvas.create_line(10, bottom + 1, width - 10, bottom + 1, fill=BORDER)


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


def run():
    _enable_dpi_awareness()
    app = App()
    _scale_for_dpi(app)
    app.mainloop()


if __name__ == "__main__":
    run()

