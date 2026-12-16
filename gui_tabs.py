# -*- coding: utf-8 -*-
"""
gui_tabs.py —— 图形界面的六个页签

从 gui.py 拆出来的：每个页签只管自己那一屏的布局和交互，
主窗口（App）、教材切换、全局快捷键留在 gui.py。
两边共用同一套数据层与弹窗，互相之间不 import，避免绕成环。
"""

import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import app_state
import bulk_import
import cloze
import config
import db
import export
import file_parser
import grading
import linker
import mathcheck
import outline
import paper
import questions
import search
import slide_exercises
from console import normalize_answer
from dialogs import (
    AddExerciseDialog, BankWindow, EditPointDialog, PaperDialog, WrongBookWindow,
)
from flows import _save_points, page_text
from main import guess_title
from ui_widgets import (
    ACCENT_LIGHT, BG, BLUE, BLUE_DARK, BORDER, CARD, FONT, FONT_HUGE, FONT_SMALL,
    GOLD, INK, MUTED, SOFT, SUPPORTED, WASH, read_only_text, scroll_pair, set_text,
)


def _row_get(row, key, default=None):
    """
    取字段：题库里是 sqlite3.Row，挖空题是 dict，两者都可能在 _show_question 里出现。
    Row 没有 .get()，直接 question.get("page") 会让普通自测在打开题目时崩掉。
    """
    try:
        return row[key]
    except (IndexError, KeyError):
        return default


class ReviewTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.queue = []
        self.index = 0
        self._book_id = None
        self.staying = False        # True 表示这张已经记过分、停在答案上等翻页
        self.revealed = False       # 答案有没有展开过：没展开不能打分
        self.undo_stack = []        # 每次打分的旧调度，支持连续撤销几步

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=24, pady=(16, 0))

        # 三个数字块：数字大、标签小，比一整行“待复习 X 条 · 已复习 Y 条”更好扫
        stats = tk.Frame(head, bg=BG)
        stats.pack(side="left")
        self.due_value = self._stat_block(stats, "待复习", color=BLUE)
        self.done_value = self._stat_block(stats, "已复习")
        self.streak_value = self._stat_block(stats, "连续天数")

        ttk.Button(head, text="重新抽取", style="Ghost.TButton",
                   command=self.refresh).pack(side="right", pady=(6, 0))
        self.undo_btn = ttk.Button(head, text="撤销上一次", style="Ghost.TButton",
                                   command=self.undo)
        self.undo_btn.pack(side="right", padx=(0, 8), pady=(6, 0))
        self.undo_btn.state(["disabled"])

        ttk.Button(head, text="挖空热身", style="Ghost.TButton",
                   command=self.start_cloze).pack(side="right", padx=(0, 8), pady=(6, 0))

        # 目标进度单独一行，细一点，不跟数字抢
        goal_row = tk.Frame(self, bg=BG)
        goal_row.pack(fill="x", padx=24, pady=(2, 0))
        tk.Label(goal_row, text="今日目标", bg=BG, fg=MUTED, font=FONT_SMALL).pack(side="left")
        # 目标可改：以前写死在 config 里，想多背几条只能去改代码
        self.goal_var = tk.StringVar(value=str(app_state.get_daily_goal()))
        self.goal_box = ttk.Spinbox(goal_row, from_=app_state.DAILY_GOAL_MIN,
                                    to=app_state.DAILY_GOAL_MAX, width=4,
                                    textvariable=self.goal_var, command=self._apply_goal)
        self.goal_box.pack(side="left", padx=(6, 10))
        self.goal_box.bind("<Return>", lambda _e: self._apply_goal())
        self.goal_box.bind("<FocusOut>", lambda _e: self._apply_goal())
        self.progress = ttk.Progressbar(goal_row, length=240, mode="determinate",
                                        style="Thin.Horizontal.TProgressbar")
        self.progress.pack(side="left", padx=(0, 8))
        self.progress_text = tk.Label(goal_row, text="", bg=BG, fg=MUTED, font=FONT_SMALL)
        self.progress_text.pack(side="left")

        card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=24, pady=(10, 18))
        # 左侧一条墨绿细线，像书页的装订边，给大块白卡一个落点
        tk.Frame(card, bg=BLUE, width=3).place(x=1, y=1, relheight=1)

        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=28, pady=(20, 16))

        self.meta_label = tk.Label(inner, text="", fg=MUTED, bg=CARD, font=FONT_SMALL, anchor="w")
        self.meta_label.pack(fill="x")

        # 题型标签：做成一个小色块，别和正文挤在一起
        tag_row = tk.Frame(inner, bg=CARD)
        tag_row.pack(fill="x", pady=(8, 0))
        self.tag_label = tk.Label(tag_row, text="", fg=BLUE, bg=ACCENT_LIGHT, font=FONT_SMALL,
                                  padx=9, pady=3, anchor="w")
        self.tag_label.pack(side="left")

        self.prompt_label = tk.Label(inner, text="", font=FONT_HUGE, bg=CARD, fg=INK,
                                     wraplength=900, justify="left", anchor="w")
        self.prompt_label.pack(fill="x", pady=(10, 10))

        tk.Frame(inner, height=1, bg=BORDER).pack(fill="x", pady=(0, 10))

        tk.Label(inner, text="答案", fg=MUTED, bg=CARD, font=FONT_SMALL,
                 anchor="w").pack(fill="x", pady=(0, 3))
        answer_wrap = tk.Frame(inner, bg=CARD)
        answer_wrap.pack(fill="both", expand=True)
        self.answer = read_only_text(answer_wrap, height=8, bg=WASH, highlightthickness=1)
        self.answer.configure(padx=14, pady=10, spacing1=2, spacing3=4)
        self.answer.pack(side="left", fill="both", expand=True)
        scroll_pair(answer_wrap, self.answer, bg=WASH)

        buttons = tk.Frame(inner, bg=CARD)
        buttons.pack(fill="x", pady=(14, 0))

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

        self.skip_btn = ttk.Button(buttons, text="下一题（跳过）", style="TButton", command=self.skip)
        self.skip_btn.pack(side="right")

        self.note_label = tk.Label(inner, text="", fg=MUTED, bg=CARD, font=FONT_SMALL, anchor="w")
        self.note_label.pack(fill="x", pady=(10, 0))

    def start_cloze(self):
        """从今日复习直接切到挖空：先拿到期知识点过一遍，再回来看完整卡片。"""
        self.app.notebook.select(self.app.tab_quiz)
        self.app.tab_quiz.start_cloze()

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
        self.undo_stack.clear()
        self.undo_btn.state(["disabled"])
        self._update_stat()
        if same_book and self.queue and self.index < len(self.queue):
            return

        limit = int(getattr(config, "REVIEW_LIMIT", 30) or 30)
        self.queue = list(db.due_points(book["id"], limit=limit))
        self.index = 0
        self._show()

    def _stat_block(self, parent, caption, color=INK):
        box = tk.Frame(parent, bg=BG)
        box.pack(side="left", padx=(0, 34))
        value = tk.Label(box, text="0", font=("Microsoft YaHei UI", 19, "bold"),
                         bg=BG, fg=color, anchor="w")
        value.pack(anchor="w")
        tk.Label(box, text=caption, font=FONT_SMALL, bg=BG, fg=MUTED).pack(anchor="w")
        return value

    def _apply_goal(self):
        """改目标后立刻存盘；乱填（空、字母、超范围）就恢复成当前值，不报错。"""
        number = app_state.set_daily_goal(self.goal_var.get())
        self.goal_var.set(str(number))
        self._update_stat()

    def _update_stat(self):
        book = self.app.book
        if not book:
            return
        due = db.count_due(book["id"])
        done = db.reviewed_today(book["id"])
        goal = app_state.get_daily_goal()
        streak = db.streak(book["id"])

        self.due_value.configure(text=str(due))
        self.done_value.configure(text=str(done))
        self.streak_value.configure(text=str(streak))

        # 进度条按「每日目标」走，而不是按今天还剩多少：目标是固定的，看得见终点
        self.progress.configure(maximum=goal, value=min(done, goal))
        if done >= goal:
            self.progress_text.configure(text=f"{goal} / {goal}　目标已完成 ✓", fg=BLUE_DARK)
        else:
            self.progress_text.configure(text=f"{min(done, goal)} / {goal}", fg=MUTED)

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
        self.revealed = False
        self.note_label.configure(text="")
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
        self.revealed = True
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
        # 还没看答案就打不了分：否则按一下 3，这张卡就直接排到几天后了
        if not stay and not self.revealed:
            self.note_label.configure(text="先按空格看答案，再给自己打分。")
            return
        # 打分前先留一份旧调度，手滑点错档位还能退回去（可以连退几步）
        self.undo_stack.append({
            "kp_id": kp["id"], "ease": kp["ease"],
            "interval_days": kp["interval_days"], "reps": kp["reps"],
            "due_date": kp["due_date"], "last_review": kp["last_review"],
            "index": self.index,
        })
        del self.undo_stack[:-20]          # 只留最近 20 步，别一路吃内存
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
            self.revealed = True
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
        """把上一步的打分退回去：间隔、ease、次数、到期日都还原。可以连续退。"""
        if not self.undo_stack:
            return
        snapshot = self.undo_stack.pop()
        db.revert_review(snapshot["kp_id"], snapshot["ease"],
                         snapshot["interval_days"], snapshot["reps"],
                         snapshot["due_date"], snapshot["last_review"])
        self.index = snapshot["index"]
        self.staying = False
        self._update_stat()
        self._show()
        remain = len(self.undo_stack)
        self.note_label.configure(
            text="已撤销上一条的评分，这张重新作答"
                 + (f"（还能再退 {remain} 步）" if remain else ""))
        if not remain:
            self.undo_btn.state(["disabled"])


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
                                  bg=CARD, fg=INK, selectbackground=ACCENT_LIGHT,
                                  selectforeground=INK, highlightthickness=0)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scroll_pair(left, self.listbox, bg=CARD)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        right = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        tk.Frame(right, bg=BLUE, width=3).place(x=1, y=1, relheight=1)

        detail_wrap = tk.Frame(right, bg=CARD)
        detail_wrap.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        self.detail = read_only_text(detail_wrap, height=14, bg=WASH)
        self.detail.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.detail.pack(side="left", fill="both", expand=True)
        scroll_pair(detail_wrap, self.detail, bg=WASH)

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
        tk.Label(self, text="支持 txt / md / pdf / pptx / docx；扫描版 PDF、旧版 .ppt 和 .doc 读不出文字。",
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

        ex_bar = tk.Frame(self, bg=BG)
        ex_bar.pack(fill="x", padx=24, pady=(0, 8))
        tk.Label(ex_bar, text="PPT 例题", font=FONT, bg=BG, fg=INK).pack(side="left")
        tk.Label(ex_bar, text="页范围", fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left", padx=(8, 4))
        self.page_from = tk.StringVar(value="1")
        self.page_to = tk.StringVar(value="")
        ttk.Entry(ex_bar, textvariable=self.page_from, width=5, font=FONT).pack(side="left")
        tk.Label(ex_bar, text="到", fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left", padx=4)
        ttk.Entry(ex_bar, textvariable=self.page_to, width=5, font=FONT).pack(side="left")
        tk.Label(ex_bar, text="（留空=最后一页）", fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left", padx=4)
        self.with_images = tk.BooleanVar(value=True)
        ttk.Checkbutton(ex_bar, text="连图一起抽", variable=self.with_images).pack(
            side="left", padx=(8, 0))
        ttk.Button(ex_bar, text="从 PPT 抽例题入题库…", style="Ghost.TButton",
                   command=self.import_slide_exercises).pack(side="left", padx=(10, 8))
        tk.Label(ex_bar, text="有答案或代码示例才抽；改错题连代码一起搬；图取不到就截整页。",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left")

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
        self.log = read_only_text(log_wrap, height=15, bg=WASH)
        self.log.configure(padx=14, pady=12)
        self.log.pack(side="left", fill="both", expand=True)
        scroll_pair(log_wrap, self.log, bg=WASH)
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
            filetypes=[("课件文件", "*.txt *.md *.pdf *.pptx *.docx"), ("所有文件", "*.*")],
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

    def import_slide_exercises(self):
        """从 PPT 指定页范围里抽例题，直接进题库。"""
        book = self.app.book
        if not book:
            messagebox.showwarning("先选教材", "请先在「资料导入」页新建教材，或导入演示数据。")
            return
        try:
            start = int(self.page_from.get().strip() or "1")
            end_text = self.page_to.get().strip()
            end = int(end_text) if end_text else None
        except ValueError:
            messagebox.showwarning("页数不对", "页范围只能填数字，比如 1 到 30；最后一页可以留空。")
            return
        if start < 1 or (end is not None and end < start):
            messagebox.showwarning("页数不对", "起始页至少是 1，结束页不能比起始页小。")
            return

        path = filedialog.askopenfilename(
            title="选择要抽例题的 PPT",
            filetypes=[("PowerPoint 文件", "*.pptx"), ("所有文件", "*.*")],
        )
        if not path:
            return

        self.run_slide_import(Path(path), start, end)

    def run_slide_import(self, path, start, end):
        """真正干活的那段，路径已经选定；单独拆出来方便脚本复现和截图。"""
        scope = f"第 {start}–{end} 页" if end else f"第 {start} 页起"
        self._log(f"从 {Path(path).name} 抽例题（{scope}）…")
        self.update()
        book = self.app.book
        self.configure(cursor="watch")
        self.update()
        try:
            result = slide_exercises.import_from_pptx(
                book["id"], Path(path), start, end,
                render_images=bool(self.with_images.get()))
        finally:
            self.configure(cursor="")
        if not result["pages"]:
            self._log(f"  ✗ 这几页没有读到文字（{result['slides_hint']}）。")
            return

        self._log(f"  读到 {result['pages']} 页，认出 {result['found']} 道题："
                  f"入库 {result['added']} 道")
        self._log(f"  题目章节记为「{result['chapter'] or '未分章'}」（跟着 PPT 文件名走）")
        if result.get("chapter_fixed"):
            self._log(f"  有 {result['chapter_fixed']} 道旧题目的章节被改成了这个名字")
        if result["duplicate"]:
            self._log(f"  跳过 {result['duplicate']} 道：题库里已经有同样的题")
        if result["no_answer"]:
            self._log(f"  跳过 {result['no_answer']} 道：没题干或没写答案（空答案没法判分），"
                      "想留的话可以用「录入习题…」自己补答案")
            if result.get("skipped"):
                pages = "、".join(result["skipped"][:6])
                more = " 等" if len(result["skipped"]) > 6 else ""
                self._log(f"    没抽成的是：{pages}{more}")
        if result["with_image"]:
            note = f"，其中 {result['with_image']} 道带图"
            if result["rendered_pages"]:
                note += f"（{result['rendered_pages']} 张是 PowerPoint 导的整页）"
            self._log("  " + note.lstrip("，"))
        elif result["found"]:
            self._log("  没有配上图：这几页既没有嵌入图片，整页导出也没成功"
                      "（需要本机装 PowerPoint）。")
        for entry in result["examples"]:
            text = " ".join(entry["question"].split())
            self._log(f"    · 第 {entry['page']} 页 {entry['label']}（{entry['qtype']}）{text[:36]}")
        if result["added"]:
            self._log("—— 已进题库，到「习题练习」选章节就能抽到。")
            self.app.refresh_all()
        else:
            self._log("—— 没有新增题目。")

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
        self.round_kind = "quiz"  # quiz / cloze / paper，收尾时话术不一样
        self.skipped = 0         # 主动跳过的题，不计分、不进错题本
        self.paper_scores = []   # 模拟卷：每题几分
        self.paper_earned = 0.0  # 模拟卷：已经拿到多少分
        self.paper_started = 0.0 # 模拟卷：开考时间，用来算用时
        self.paper_saved = False # 交卷成绩只记一次
        self.drill_chapter = ""  # 章节小测：练的是哪一章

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
        ttk.Button(top, text="挖空复习", style="Ghost.TButton",
                   command=self.start_cloze).pack(side="left")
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
        ttk.Button(tools, text="题库…", style="Ghost.TButton",
                   command=self.open_bank).pack(side="left")
        self.tools_hint = tk.Label(
            tools, text="题库不够时在这里补录；做错的题会进错题本。",
            fg=MUTED, bg=BG, font=FONT_SMALL)
        self.tools_hint.pack(side="left", padx=6)

        card = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=24, pady=(8, 18))
        tk.Frame(card, bg=BLUE, width=3).place(x=1, y=1, relheight=1)

        self.question_label = tk.Label(card, text="选好章节和题数，点「开始自测」。",
                                       font=("Microsoft YaHei UI", 15), bg=CARD, fg=INK,
                                       wraplength=980, justify="left", anchor="w")
        self.question_label.pack(fill="x", padx=26, pady=(22, 10))

        self.image_frame = tk.Frame(card, bg=CARD)
        self.image_frame.pack(fill="x", padx=26, pady=(0, 4))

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
        self.skip_btn = ttk.Button(answer_row, text="跳过", style="Ghost.TButton",
                                   command=self.skip)
        self.skip_btn.pack(side="left", padx=(8, 0))

        self.judge_frame = tk.Frame(card, bg=CARD)
        self.judge_frame.pack(fill="x", padx=26)

        tk.Frame(card, height=1, bg=BORDER).pack(fill="x", padx=26, pady=(6, 12))

        tk.Label(card, text="批改", fg=MUTED, bg=CARD, font=FONT_SMALL,
                 anchor="w").pack(fill="x", padx=26)
        feedback_wrap = tk.Frame(card, bg=CARD)
        feedback_wrap.pack(fill="both", expand=True, padx=26, pady=(4, 20))
        self.feedback = read_only_text(feedback_wrap, height=11, bg=WASH)
        self.feedback.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.feedback.pack(side="left", fill="both", expand=True)
        scroll_pair(feedback_wrap, self.feedback, bg=WASH)
        self._set_feedback("开始自测后，这里会显示批改：命中了哪几个要点、"
                           "漏了哪几个词、这一题得几分。")

    def refresh(self):
        book = self.app.book
        keep = self.chapter_box.get()
        values = ["全部章节"]
        if book:
            # 只列有题的章节：有知识点但没录题的那一章，选了也做不了，干脆不出现
            values += [row["chapter"] or "未分章" for row in db.exercise_chapters(book["id"])]
            # 一章还没录题，但知识点是有的——挖空自测要用到这些章节
            for row in db.chapters_of(book["id"]):
                name = row["chapter"] or "未分章"
                if name not in values and not file_parser.is_junk_chapter(row["chapter"]):
                    values.append(name)
        self.chapter_box.configure(values=values)
        if keep in values:
            self.chapter_box.set(keep)      # 切页签回来时保留原来的选择
        else:
            self.chapter_box.current(0)

    # ------------------------------------------------
    def _set_feedback(self, text):
        set_text(self.feedback, text)

    def _show_image(self, rel_path):
        """题目配图：缩到卡片宽度内显示，点一下用系统看图工具打开原图。"""
        for child in self.image_frame.winfo_children():
            child.destroy()
        self._image_ref = None
        if not rel_path:
            return
        path = Path(db.DB_PATH).parent / rel_path
        if not path.exists():
            return
        try:
            from PIL import Image, ImageTk
            image = Image.open(path)
            image.thumbnail((640, 160))
            photo = ImageTk.PhotoImage(image)
        except Exception:
            return
        holder = tk.Frame(self.image_frame, bg=CARD)
        holder.pack(anchor="w", pady=(0, 2))
        label = tk.Label(holder, image=photo, bg=CARD, cursor="hand2",
                         highlightbackground=BORDER, highlightthickness=1)
        label.pack(anchor="w")
        label.bind("<Button-1>", lambda _e: self._open_image(path))
        tk.Label(holder, text="点图看大图", fg=MUTED, bg=CARD, font=FONT_SMALL).pack(
            anchor="w", pady=(2, 0))
        self._image_ref = photo      # PhotoImage 不挂住会被回收，图就白了

    @staticmethod
    def _open_image(path):
        try:
            import os
            os.startfile(str(path))      # Windows 交给默认看图程序
        except Exception:
            pass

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

    def open_bank(self):
        """题库管理：搜题、改章节、删废题。"""
        if not self.app.book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        BankWindow(self.app, self.app, self)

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
        self.round_kind = "quiz"
        self.position = 0
        self.correct = 0
        self.wrong = 0
        self.skipped = 0
        self.cloze_revealed = 0
        self.cloze_graded = False
        self.tools_hint.configure(text="题库不够时在这里补录；做错的题会进错题本。")
        self._show_question()

    def start_paper(self, data):
        """按刚出的模拟卷开考：题序、每题分值都照卷面来，交完按分值算分。"""
        questions = [item for _qtype, picks in data["sections"] for item in picks]
        if not questions:
            return
        self.questions = questions
        self.round_kind = "paper"
        self.paper_scores = paper.score_list(dict(data, total=len(questions)))
        self.paper_earned = 0.0
        self.paper_started = time.monotonic()
        self.paper_saved = False
        self.position = 0
        self.correct = 0
        self.wrong = 0
        self.skipped = 0
        self.tools_hint.configure(text="题库不够时在这里补录；做错的题会进错题本。")
        self._show_question()

    def start_drill(self, chapter, size=5):
        """从统计页点进来：只练这一章的题，错题优先，不够就随机补。"""
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        questions = db.chapter_drill(book["id"], chapter, size=size)
        if not questions:
            messagebox.showinfo(
                "这一章还没有题",
                f"「{chapter or '未分章'}」的题库是空的。\n"
                "可以到「题库…」里补录，或者换一章练。")
            return
        self.questions = questions
        self.round_kind = "drill"
        self.drill_chapter = chapter or "未分章"
        self.position = 0
        self.correct = 0
        self.wrong = 0
        self.skipped = 0
        self.tools_hint.configure(text="题库不够时在这里补录；做错的题会进错题本。")
        self._show_question()
        try:
            self.app.notebook.select(self)
        except Exception:
            pass

    def start_cloze(self):
        """没题库也能练：拿知识点正文挖空，让人默写术语。"""
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        chapter = self.chapter_box.get()
        chapter = None if chapter in ("", "全部章节") else chapter
        try:
            size = max(1, int(self.size_box.get()))
        except ValueError:
            size = config.QUIZ_SIZE
        size = min(size, 30)

        items = cloze.build(book["id"], chapter, limit=size)
        if not items:
            messagebox.showinfo(
                "这一章没有能挖空的句子",
                "挖空是从知识点正文里挑一个术语挖掉。\n"
                "如果这里还没有内容，先去「资料导入」导课件；\n"
                "如果这一章的句子都太短，换「全部章节」再试。")
            return

        self.questions = items
        self.round_kind = "cloze"
        self.position = 0
        self.correct = 0
        self.wrong = 0
        self.skipped = 0
        self.cloze_revealed = 0
        self.cloze_graded = False
        self.tools_hint.configure(
            text="挖空复习：先拿今天到期的知识点填空，答完按 1/2/3 打分，和「今日复习」共用排期。")
        self._show_question()
        try:
            self.app.notebook.select(self)
        except Exception:
            pass

    def _show_question(self):
        self._clear_options()
        self.answer_entry.delete(0, "end")

        if self.position >= len(self.questions):
            self.mode = "done"
            self.progress_label.configure(text="")
            self.question_label.configure(text="这一轮做完了。")
            self._show_image("")
            wrong = getattr(self, "wrong", 0)
            skipped = getattr(self, "skipped", 0)
            if self.round_kind == "drill":
                summary = (f"「{self.drill_chapter or '未分章'}」小测："
                           f"答对 {self.correct} / {len(self.questions)} 题"
                           f"（{self.correct / max(1, len(self.questions)) * 100:.0f}%）")
                if wrong:
                    summary += "\n\n做错的题已经进错题本，对应的原文也放回了明天的复习队列。"
                    summary += "\n回「学习统计」看看这一章的正确率有没有往上走。"
                else:
                    summary += "\n\n全对，这一章可以暂时放心了。"
            elif self.round_kind == "paper":
                full = sum(self.paper_scores)
                seconds = int(max(0, time.monotonic() - self.paper_started)) if self.paper_started else 0
                summary = (f"模拟卷交卷：{self.paper_earned:g} / {full:g} 分　"
                           f"答对 {self.correct} / {len(self.questions)} 题"
                           f"（正确率 {self.correct / max(1, len(self.questions)) * 100:.0f}%）"
                           f"　用时 {seconds // 60} 分 {seconds % 60} 秒")
                if self.app.book and not self.paper_saved:
                    db.add_paper_result(self.app.book["id"], self.paper_earned, full,
                                        self.correct, len(self.questions), seconds)
                    self.paper_saved = True
                    summary += "\n\n这次成绩已记到「学习统计 → 最近模拟卷」。"
                if wrong:
                    summary += "\n\n错题对应的原文已经放回明天的复习队列，明天会自动出现。"
            elif self.round_kind == "cloze":
                summary = (f"这轮挖空复习：{len(self.questions)} 条，"
                           f"答对 {self.correct} 条")
                if self.cloze_revealed:
                    summary += f"，看答案 {self.cloze_revealed} 条"
                summary += ("\n\n打过分的条目已经写进「今日复习」："
                            "忘了的明天再来，模糊和记得的按间隔往后排。")
            else:
                summary = (f"本次得分：{self.correct}/{len(self.questions)}　"
                           f"正确率 {self.correct / max(1, len(self.questions)) * 100:.0f}%")
                if wrong:
                    summary += "\n\n错题对应的原文已经放回明天的复习队列，明天会自动出现。"
            if skipped:
                if self.round_kind == "cloze":
                    summary += f"\n跳过 {skipped} 条：没有打分，也就不会改动复习计划。"
                else:
                    summary += f"\n跳过 {skipped} 题：不计分，也不会进错题本。"
            elif self.round_kind != "cloze" and not wrong:
                summary += "\n\n全对，没有错题需要回流。"
            self._set_feedback(summary)
            self.submit_btn.configure(state="disabled")
            self.skip_btn.configure(state="disabled")
            self.app.tab_stats.refresh()
            return

        self.current = self.questions[self.position]
        self.mode = "answering"
        self.submit_btn.configure(state="normal")
        self.skip_btn.configure(state="normal")
        if self.round_kind == "paper":
            worth = (self.paper_scores[self.position]
                     if self.position < len(self.paper_scores) else 0)
            self.progress_label.configure(
                text=f"模拟卷　第 {self.position + 1} / {len(self.questions)} 题"
                     f"（本题 {worth:g} 分）")
        elif self.round_kind == "drill":
            self.progress_label.configure(
                text=f"章节小测　第 {self.position + 1} / {len(self.questions)} 题")
        elif self.round_kind == "cloze":
            tag = "今天到期" if _row_get(self.current, "due") else "新内容热身"
            self.progress_label.configure(
                text=f"挖空复习　第 {self.position + 1} / {len(self.questions)} 条　·　{tag}")
        else:
            self.progress_label.configure(text=f"第 {self.position + 1} / {len(self.questions)} 题")

        question = self.current
        if self.round_kind == "cloze":
            head = f"[{question['chapter'] or '未分章'}]　挖空复习\n\n{question['question']}"
        else:
            head = f"[{question['chapter'] or '未分章'}]　{question['qtype']}\n\n{question['question']}"
        if _row_get(question, "page"):
            head += f"\n（原文第 {question['page']} 页）"
        self.question_label.configure(text=head)

        if question["qtype"] == "选择" and question["options"]:
            for line in question["options"].replace("；", "\n").splitlines():
                if line.strip():
                    tk.Label(self.options_frame, text=line.strip(), font=FONT,
                             bg=CARD, anchor="w").pack(fill="x")

        self._show_image(_row_get(question, "image"))
        if self.round_kind == "cloze":
            self._set_feedback("先自己填方框；不会就点「不会，看答案」。"
                               "答完按 1 忘了 / 2 模糊 / 3 记得 打分，这条会写进今日复习。")
            ttk.Button(self.judge_frame, text="不会，看答案", style="Ghost.TButton",
                       command=self.reveal_cloze).pack(side="left", padx=(0, 8))
        else:
            self._set_feedback("写完答案点「提交」，这里会显示批改：命中了哪些要点、漏了什么、得几分。")
        self.answer_entry.focus_set()

    def skip(self):
        """跳过这题：不计分、不记作答记录，最后汇总里单独报跳过了几题。"""
        if self.mode != "answering":
            return
        self.skipped = getattr(self, "skipped", 0) + 1
        self.position += 1
        self._show_question()

    def submit(self):
        if self.mode not in ("answering",) or not self.current:
            return
        question = self.current
        typed = self.answer_entry.get().strip()

        if question["qtype"] == "挖空":
            self._finish(cloze.check(typed, question["answer"]))
            return

        if question["qtype"] in ("简答", "论述", "问答"):
            self.mode = "judging"
            self.submit_btn.configure(state="disabled")
            self.skip_btn.configure(state="disabled")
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
            self.skip_btn.configure(state="disabled")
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
        # 简答/计算题以前必须先点三选一才出现「下一题」，没想好判对判错就卡在这一步。
        # 直接给一个出口：按参考判分记下，然后翻页。
        ttk.Button(self.judge_frame, text="下一题 ▶", style="TButton",
                   command=lambda: self._judge_and_next(accept)).pack(side="left", padx=(8, 0), pady=4)

    def _judge_and_next(self, accept):
        if self.mode != "judging":
            return
        self.judge(accept)
        self._next()

    def judge(self, ok):
        if self.mode != "judging":
            return
        self._finish(ok)

    def _finish(self, ok):
        question = self.current
        if _row_get(question, "qtype") == "挖空":
            self._finish_cloze(ok)
            return
        db.record_attempt(question["id"], self.answer_entry.get().strip(), 1 if ok else 0)
        if ok:
            self.correct += 1
            if self.round_kind == "paper" and self.position < len(self.paper_scores):
                self.paper_earned += self.paper_scores[self.position]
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

    def reveal_cloze(self):
        """不会就摊牌：把答案和原句摆出来，再按真实回忆程度打分。"""
        if self.mode != "answering" or not self.current:
            return
        self._finish_cloze(False, revealed=True)

    def _finish_cloze(self, ok, revealed=False):
        """挖空答完先给原文和答案，再用 1/2/3 写进和「今日复习」同一套 SRS。"""
        question = self.current
        self.cloze_graded = False
        if ok:
            self.correct += 1
        elif revealed:
            self.cloze_revealed += 1
        else:
            self.wrong += 1

        if ok:
            lines = [f"✓ 答对了，方框里是「{question['answer']}」"]
        elif revealed:
            lines = [f"方框里是「{question['answer']}」"]
        else:
            lines = [f"✗ 差一点，方框里是「{question['answer']}」"]
        content = _row_get(question, "content")
        if content:
            lines.append(f"原文：{content}")
        where = f"第 {question['page']} 页" if _row_get(question, "page") else "原文"
        lines.append(f"来源：{where} · {question['chapter'] or '未分章'}")
        lines.append("给这条打个分：1 忘了（明天再来） / 2 模糊 / 3 记得。"
                     "打分后会写进「今日复习」，和完整卡片共用一套排期。")
        self._set_feedback("\n".join(lines))

        self.mode = "judging"
        self.submit_btn.configure(state="disabled")
        self.skip_btn.configure(state="disabled")
        for child in self.judge_frame.winfo_children():
            child.destroy()
        tk.Label(self.judge_frame, text="这条记得怎么样？", bg=CARD, fg=MUTED,
                 font=FONT_SMALL).pack(side="left", padx=(0, 10))
        ttk.Button(self.judge_frame, text="1 忘了", style="Ghost.TButton",
                   command=lambda: self._grade_cloze(1)).pack(side="left", padx=(0, 6), pady=4)
        ttk.Button(self.judge_frame, text="2 模糊", style="Ghost.TButton",
                   command=lambda: self._grade_cloze(2)).pack(side="left", padx=(0, 6), pady=4)
        ttk.Button(self.judge_frame, text="3 记得", style="Primary.TButton",
                   command=lambda: self._grade_cloze(3)).pack(side="left", pady=4)

    def _grade_cloze(self, grade):
        """把这条挖空写进复习计划；写一次就锁住，防止连点改乱间隔。"""
        if self.mode != "judging" or not self.current or self.cloze_graded:
            return
        if _row_get(self.current, "qtype") != "挖空":
            return
        question = self.current
        result = db.apply_review(question["kp_id"], grade)
        self.cloze_graded = True
        from srs import describe
        names = {1: "忘了", 2: "模糊", 3: "记得"}
        note = f"✓ 已记为「{names.get(grade, grade)}」"
        if result:
            note += f"，下次复习：{describe(result[0])}"
        note += "。这条已经计入今日复习，回「今日复习」能看到进度变化。"
        self._append_feedback(note)
        for child in self.judge_frame.winfo_children():
            child.destroy()
        ttk.Button(self.judge_frame, text="下一题 ▶", style="Primary.TButton",
                   command=self._next).pack(side="left", pady=4)
        try:
            self.app.tab_review._update_stat()
        except Exception:
            pass
        try:
            self.app.tab_stats.refresh()
        except Exception:
            pass

    def _append_feedback(self, text):
        self.feedback.configure(state="normal")
        self.feedback.insert("end", "\n\n" + text)
        self.feedback.see("end")
        self.feedback.configure(state="disabled")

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
        self.only_key = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="只看标记重点", variable=self.only_key,
                        command=self._show).pack(side="right", padx=(0, 10))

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
        self.detail = read_only_text(right, height=14, wrap="char", bg=WASH)
        self.detail.configure(padx=14, pady=12, spacing1=2, spacing3=4)
        self.detail.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=14)
        scroll_pair(right, self.detail, bg=WASH)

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
        only_key = bool(self.only_key.get())
        if only_key:
            ranked = [item for item in ranked if item[2]["is_key"]]
        box = self.detail
        box.configure(state="normal")
        box.delete("1.0", "end")

        if not ranked:
            box.insert("end", "这一章还没有标记重点。\n"
                              "在「知识点检索」里找到要背的条目，点「标为重点」，回来就能只看这些。")
            box.configure(state="disabled")
            return

        # 用标签把「序号 / 正文 / 出处」分成三层，正文首行缩进对齐，不再是一坨
        box.tag_configure("head", font=("Microsoft YaHei UI", 14, "bold"),
                          foreground=INK, spacing3=4)
        box.tag_configure("sub", font=FONT_SMALL, foreground=MUTED, spacing3=14)
        box.tag_configure("num", font=("Microsoft YaHei UI", 11, "bold"), foreground=BLUE,
                          spacing1=10, spacing3=2)
        box.tag_configure("star", font=("Microsoft YaHei UI", 11, "bold"), foreground=GOLD)
        box.tag_configure("body", font=FONT, foreground=INK, lmargin2=44,
                          spacing1=10, spacing3=3)
        box.tag_configure("meta", font=FONT_SMALL, foreground=MUTED, lmargin1=44,
                          lmargin2=44, spacing3=4)
        box.configure(tabs=(44,))

        key_count = sum(1 for _s, _d, kp in ranked if kp["is_key"])
        box.insert("end", f"{chapter}\n", "head")
        if only_key:
            box.insert("end", f"只看标记重点：{len(ranked)} 条　·　按重点分从高到低\n", "sub")
        else:
            box.insert("end", f"共 {len(ranked)} 条　·　标了重点 {key_count} 条　·　按重点分从高到低\n", "sub")

        for index, (score, signals, kp) in enumerate(ranked, start=1):
            box.insert("end", f"{index:02d}", "num")
            if kp["is_key"]:
                box.insert("end", " ★", "star")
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
        tk.Label(trend_card, text="近 7 天复习量", fg=BLUE, bg=CARD,
                 font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", padx=16, pady=(10, 0))
        self.trend = tk.Canvas(trend_card, height=88, bg=CARD, highlightthickness=0)
        self.trend.pack(fill="x", padx=10, pady=(2, 8))
        self.trend.bind("<Configure>", lambda _e: self._draw_trend())

        # 下半区左右分栏：左边章节正确率（主），右边最近模拟卷
        bottom = tk.Frame(self, bg=BG)
        bottom.pack(fill="both", expand=True, padx=24, pady=(12, 18))

        table_card = tk.Frame(bottom, bg=CARD, highlightbackground=BORDER,
                              highlightthickness=1)
        table_card.pack(side="left", fill="both", expand=True)
        head = tk.Frame(table_card, bg=CARD)
        head.pack(fill="x", padx=16, pady=(10, 0))
        tk.Label(head, text="章节正确率（越低越该补，排在上面）", fg=BLUE,
                 bg=CARD, font=("Microsoft YaHei UI", 9, "bold")).pack(side="left")
        ttk.Button(head, text="练这一章", style="CardAction.TButton",
                   command=self.drill).pack(side="right")
        tk.Label(head, text="双击也行", fg=MUTED, bg=CARD,
                 font=FONT_SMALL).pack(side="right", padx=6)
        self.chapter_empty = tk.Label(table_card, text="", bg=CARD, fg=MUTED,
                                      font=FONT_SMALL, anchor="w", justify="left")
        self.chapter_empty.pack(fill="x", padx=16, pady=(2, 0))

        columns = ("chapter", "total", "correct", "rate")
        self.tree = ttk.Treeview(table_card, columns=columns, show="headings", height=8)
        for key, title, width in (
            ("chapter", "章节", 260),
            ("total", "做题数", 80),
            ("correct", "正确", 70),
            ("rate", "正确率", 80),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center" if key != "chapter" else "w")
        self.tree.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=14)
        scroll_pair(table_card, self.tree, bg=CARD)
        self.tree.tag_configure("idle", foreground=MUTED)
        self.tree.bind("<Double-1>", lambda _e: self.drill())

        paper_card = tk.Frame(bottom, width=404, bg=CARD, highlightbackground=BORDER,
                              highlightthickness=1)
        paper_card.pack(side="left", fill="y", padx=(12, 0))
        paper_card.pack_propagate(False)
        tk.Label(paper_card, text="最近模拟卷", fg=BLUE, bg=CARD,
                 font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", padx=14, pady=(10, 0))
        paper_columns = ("time", "score", "right", "duration")
        self.paper_tree = ttk.Treeview(paper_card, columns=paper_columns,
                                       show="headings", height=6)
        for key, title, width in (
            ("time", "时间", 128),
            ("score", "得分", 78),
            ("right", "答对", 68),
            ("duration", "用时", 86),
        ):
            self.paper_tree.heading(key, text=title)
            self.paper_tree.column(key, width=width, anchor="center")
        self.paper_tree.pack(fill="x", padx=12, pady=(4, 6))
        self.paper_empty = tk.Label(paper_card, text="", bg=CARD, fg=MUTED,
                                    font=FONT_SMALL, wraplength=360, justify="left")
        self.paper_empty.pack(anchor="w", fill="x", padx=14, pady=(0, 8))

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

        rows = list(db.chapter_overview(book["id"]))
        # 做过的排在前面，正确率低的更靠上；还没练过的垫底，但也要列出
        rows.sort(key=lambda row: (0 if row["total"] else 1,
                                   (row["correct"] or 0) / (row["total"] or 1),
                                   row["chapter"] or ""))
        if rows:
            self.chapter_empty.pack_forget()
        else:
            self.chapter_empty.configure(text="题库还是空的。先到「习题练习 → 加一道」"
                                              "或「资料导入」抽几道题，这里就会按章节列出来。")
        for row in rows:
            total_q = row["total"] or 0
            right = row["correct"] or 0
            chapter = row["chapter"] or "未分章"
            if total_q:
                self.tree.insert("", "end",
                                 values=(chapter, total_q, right,
                                         f"{right / total_q * 100:.0f}%"))
            else:
                self.tree.insert("", "end", tags=("idle",),
                                 values=(chapter, "—", "—", "还没练"))

        self._fill_papers(book["id"])
        self._draw_trend()

    def drill(self):
        """选中哪一章，就针对这一章来 5 道题（错题优先）。"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("先选一章", "在左边表格里点一行，再点「练这一章」。", parent=self)
            return
        chapter = self.tree.item(selection[0], "values")[0]
        chapter = "" if chapter == "未分章" else chapter
        self.app.tab_quiz.start_drill(chapter, size=5)

    def _fill_papers(self, book_id):
        """最近模拟卷：只显示最近 5 次，多了反而看不出趋势。"""
        for row in self.paper_tree.get_children():
            self.paper_tree.delete(row)
        rows = db.paper_results(book_id, limit=5)
        for row in rows:
            seconds = int(row["seconds"] or 0)
            self.paper_tree.insert("", "end", values=(
                (row["created_at"] or "")[:16],
                f"{row['earned']:g} / {row['full']:g}",
                f"{row['correct']} / {row['total']}",
                f"{seconds // 60} 分 {seconds % 60} 秒",
            ))
        if rows:
            self.paper_empty.configure(
                text=f"共 {len(rows)} 次记录（最多显示 5 次）。做完模拟卷会自动记在这里。")
        else:
            self.paper_empty.configure(
                text="还没做过模拟卷。习题页 →「出模拟卷…」→ 预览窗里点「按这套卷子开考」，"
                     "交卷后成绩会记在这里。")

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
