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
import db
import demo_data
import export
import file_parser
import grading
import linker
import outline
import paper
import search
from main import _save_points, guess_title, normalize_answer, page_text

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


# ================================================================ 小工具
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


# ================================================================ 主窗口
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("课程复习助手 · 图形版")
        self.geometry("1080x760")
        self.minsize(940, 640)
        self.configure(bg=BG)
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
                 font=("Microsoft YaHei UI", 14, "bold")).pack(side="left", padx=18, pady=13)

        self.book_var = tk.StringVar()
        self.book_box = ttk.Combobox(bar, textvariable=self.book_var,
                                     state="readonly", width=32, font=FONT)
        self.book_box.pack(side="right", padx=(8, 18), pady=13)
        self.book_box.bind("<<ComboboxSelected>>", self._on_book_change)
        tk.Label(bar, text="当前教材", bg=BLUE, fg="#d6e6f7", font=FONT).pack(side="right")

    def _build_body(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=9)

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
            self.tab_review.reveal()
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

        head = tk.Frame(self)
        head.pack(fill="x", padx=14, pady=(12, 4))
        self.stat_label = tk.Label(head, text="", font=FONT_TITLE, bg=BG, anchor="w")
        self.stat_label.pack(side="left")

        ttk.Button(head, text="重新抽取", command=self.refresh).pack(side="right")
        self.progress = ttk.Progressbar(head, length=220, mode="determinate")
        self.progress.pack(side="right", padx=12)

        card = tk.Frame(self, bg=CARD, highlightbackground="#dfe3e8", highlightthickness=1)
        card.pack(fill="both", expand=True, padx=14, pady=(4, 14))

        self.meta_label = tk.Label(card, text="", fg=MUTED, bg=CARD, font=FONT_SMALL, anchor="w")
        self.meta_label.pack(fill="x", padx=18, pady=(14, 2))

        self.prompt_label = tk.Label(card, text="", font=FONT_BIG, bg=CARD,
                                     wraplength=820, justify="left", anchor="w")
        self.prompt_label.pack(fill="x", padx=18, pady=(6, 10))

        tk.Label(card, text="答案", fg=MUTED, bg=CARD, font=FONT_SMALL,
                 anchor="w").pack(fill="x", padx=18)
        self.answer = read_only_text(card, height=10, bg="#f7f9fb")
        self.answer.configure(highlightthickness=1, highlightbackground="#e5e8ed")
        self.answer.pack(fill="both", expand=True, padx=18, pady=(2, 8))

        buttons = tk.Frame(card, bg=CARD)
        buttons.pack(fill="x", padx=18, pady=14)

        self.reveal_btn = ttk.Button(buttons, text="显示答案（空格）", command=self.reveal)
        self.reveal_btn.pack(side="left")

        self.grade_buttons = []
        self.grade_colors = [RED, ORANGE, GREEN]
        for text, grade, color in (("忘了 1", 1, RED), ("模糊 2", 2, ORANGE), ("记得 3", 3, GREEN)):
            button = tk.Button(
                buttons, text=text, command=lambda g=grade: self.grade(g),
                bg="#d8dce1", fg="white", activebackground=color, activeforeground="white",
                relief="flat", font=FONT, width=9, state="disabled",
                cursor="hand2", disabledforeground="#f4f5f7",
            )
            button.pack(side="left", padx=(10, 0))
            self.grade_buttons.append(button)

        self.skip_btn = ttk.Button(buttons, text="跳过这条", command=self.skip)
        self.skip_btn.pack(side="right")

        self.note_label = tk.Label(card, text="", fg=MUTED, bg=CARD, font=FONT_SMALL, anchor="w")
        self.note_label.pack(fill="x", padx=18, pady=(0, 12))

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
        self.stat_label.configure(text=f"今日待复习 {due} 条　已复习 {done} 条")
        total = due + done
        self.progress.configure(maximum=max(1, total), value=done)

    def _enable_grades(self, enabled):
        """三档反馈按钮：没看答案前是灰的，看过答案才点亮。"""
        for button, color in zip(self.grade_buttons, self.grade_colors):
            button.configure(state="normal" if enabled else "disabled",
                             bg=color if enabled else "#d8dce1")

    def _empty(self, message):
        self.queue = []
        self.index = 0
        self.note_label.configure(text="")
        self.meta_label.configure(text="")
        self.prompt_label.configure(text=message)
        set_text(self.answer, "")
        self.reveal_btn.configure(state="disabled")
        self._enable_grades(False)

    def _show(self):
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
        self.prompt_label.configure(text="提示：" + guess_title(kp["content"]))
        set_text(self.answer, "（先在脑子里过一遍，再点「显示答案」对照）")
        self.reveal_btn.configure(state="normal")
        self._enable_grades(False)

    def reveal(self):
        if not self.queue or self.index >= len(self.queue):
            return
        kp = self.queue[self.index]
        set_text(self.answer, kp["content"] + "\n\n—— " + page_text(kp))
        self.reveal_btn.configure(state="disabled")
        self._enable_grades(True)

    def grade(self, value):
        if not self.queue or self.index >= len(self.queue):
            return
        kp = self.queue[self.index]
        result = db.apply_review(kp["id"], value)
        self.index += 1
        self._update_stat()
        self._show()
        if result:
            interval, _ease, _due = result
            from srs import describe
            label = {1: "忘了", 2: "模糊", 3: "记得"}.get(value, "")
            self.note_label.configure(
                text=f"刚标记为「{label}」，「{guess_title(kp['content'])}」下次复习：{describe(interval)}"
            )

    def skip(self):
        if not self.queue:
            return
        self.index += 1
        self._show()


# ================================================================ 知识点检索
class SearchTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.results = []
        self._book_id = None

        top = tk.Frame(self)
        top.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(top, text="关键词", font=FONT, bg=BG).pack(side="left")
        self.entry = ttk.Entry(top, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, padx=8)
        self.entry.bind("<Return>", lambda e: self.do_search())
        ttk.Button(top, text="搜索", command=self.do_search).pack(side="left")

        tk.Label(self, text="也可以像课件原话那样搜，比如「循环队列」「时间复杂度」「稳定性」",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(anchor="w", padx=16)

        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=14, pady=8)

        left = tk.Frame(body, width=320)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.listbox = tk.Listbox(left, font=FONT, activestyle="none",
                                  exportselection=False, relief="flat",
                                  highlightthickness=1, highlightbackground="#dfe3e8")
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        right = tk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.detail = read_only_text(right, height=14)
        self.detail.pack(fill="both", expand=True)

        actions = tk.Frame(right)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="加入今日复习", command=self.add_to_review).pack(side="left")
        ttk.Button(actions, text="编辑这条", command=self.edit_current).pack(side="left", padx=8)
        ttk.Button(actions, text="标记/取消重点", command=self.toggle_key).pack(side="left")
        ttk.Button(actions, text="删除这条", command=self.delete_current).pack(side="left", padx=8)
        self.hint = tk.Label(actions, text="", fg=MUTED, bg=BG, font=FONT_SMALL)
        self.hint.pack(side="left", padx=8)

    def refresh(self):
        """切页签时如果教材没变，就保留上一次的检索结果，别清空。"""
        book = self.app.book
        current = book["id"] if book else None
        if current == self._book_id:
            return
        self._book_id = current
        self.listbox.delete(0, "end")
        set_text(self.detail, "")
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
                 font=FONT_TITLE, bg=BG).pack(anchor="w", padx=16, pady=(14, 2))
        tk.Label(self, text="支持 txt / md / pdf / pptx；扫描版 PDF 和旧版 .ppt 读不出文字。",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(anchor="w", padx=16)

        actions = tk.Frame(self)
        actions.pack(fill="x", padx=14, pady=10)
        ttk.Button(actions, text="选择文件…", command=self.pick_file).pack(side="left")
        ttk.Button(actions, text="选择文件夹…", command=self.pick_folder).pack(side="left", padx=8)
        ttk.Button(actions, text="新建教材…", command=self.new_book).pack(side="left")
        ttk.Button(actions, text="清理重复条目", command=self.dedupe).pack(side="left", padx=8)
        ttk.Button(actions, text="导入演示数据", command=self.load_demo).pack(side="right")

        data_bar = tk.Frame(self)
        data_bar.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(data_bar, text="数据：", fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left")
        ttk.Button(data_bar, text="导出备份…", command=self.backup).pack(side="left")
        ttk.Button(data_bar, text="从备份恢复…", command=self.restore).pack(side="left", padx=8)
        ttk.Button(data_bar, text="导出 Anki 卡片…", command=self.export_anki).pack(side="left")

        self.log = read_only_text(self, height=15)
        self.log.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    def refresh(self):
        if not self.app.book and not self.app.books:
            self._log("当前还没有教材。可以先点右上角「导入演示数据」，或者点「新建教材…」。"
                      )

    def _log(self, message):
        self.log.configure(state="normal")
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

        top = tk.Frame(self)
        top.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(top, text="章节", font=FONT, bg=BG).pack(side="left")
        self.chapter_box = ttk.Combobox(top, state="readonly", width=18, font=FONT)
        self.chapter_box.pack(side="left", padx=6)
        tk.Label(top, text="题数", font=FONT, bg=BG).pack(side="left", padx=(10, 0))
        self.size_box = ttk.Spinbox(top, from_=1, to=50, width=4, font=FONT)
        self.size_box.set(str(config.QUIZ_SIZE))
        self.size_box.pack(side="left", padx=6)
        ttk.Button(top, text="开始自测", command=self.start).pack(side="left", padx=8)
        ttk.Button(top, text="出模拟卷…", command=self.open_paper).pack(side="left")
        self.progress_label = tk.Label(top, text="", fg=MUTED, bg=BG, font=FONT)
        self.progress_label.pack(side="right")

        tools = tk.Frame(self)
        tools.pack(fill="x", padx=14, pady=(0, 2))
        ttk.Button(tools, text="录入习题…", command=self.add_exercise).pack(side="left")
        ttk.Button(tools, text="错题本…", command=self.open_wrong_book).pack(side="left", padx=8)
        tk.Label(tools, text="题库不够时在这里补录；做错的题会进错题本。",
                 fg=MUTED, bg=BG, font=FONT_SMALL).pack(side="left", padx=6)

        card = tk.Frame(self, bg=CARD, highlightbackground="#dfe3e8", highlightthickness=1)
        card.pack(fill="both", expand=True, padx=14, pady=8)

        self.question_label = tk.Label(card, text="选好章节和题数，点「开始自测」。",
                                       font=("Microsoft YaHei UI", 13), bg=CARD,
                                       wraplength=880, justify="left", anchor="w")
        self.question_label.pack(fill="x", padx=18, pady=(16, 8))

        self.options_frame = tk.Frame(card, bg=CARD)
        self.options_frame.pack(fill="x", padx=18)

        answer_row = tk.Frame(card, bg=CARD)
        answer_row.pack(fill="x", padx=18, pady=(4, 8))
        tk.Label(answer_row, text="你的答案", font=FONT, bg=CARD).pack(side="left")
        self.answer_entry = ttk.Entry(answer_row, font=FONT)
        self.answer_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.answer_entry.bind("<Return>", lambda e: self.submit())
        self.submit_btn = ttk.Button(answer_row, text="提交", command=self.submit)
        self.submit_btn.pack(side="left")

        self.judge_frame = tk.Frame(card, bg=CARD)
        self.judge_frame.pack(fill="x", padx=18)

        tk.Label(card, text="批改", fg=MUTED, bg=CARD, font=FONT_SMALL,
                 anchor="w").pack(fill="x", padx=18)
        self.feedback = read_only_text(card, height=9, bg="#f7f9fb")
        self.feedback.configure(highlightthickness=1, highlightbackground="#e5e8ed")
        self.feedback.pack(fill="both", expand=True, padx=18, pady=(2, 16))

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
                                "演示数据里自带了 14 道题，可以先点「资料导入」→「导入演示数据」。")
            return
        PaperDialog(self, self.app)

    def add_exercise(self):
        book = self.app.book
        if not book:
            messagebox.showinfo("提示", "请先导入教材或演示数据。")
            return
        AddExerciseDialog(self, self.app)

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
                                "演示数据里自带了 14 道题，可以先点「资料导入」→「导入演示数据」。\n"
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

        self._set_feedback("")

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
            for child in self.judge_frame.winfo_children():
                child.destroy()
            tip = "采纳参考判分（%s）" % ("对" if result["correct"] else "错")
            ttk.Button(self.judge_frame, text=tip,
                       command=lambda: self.judge(bool(result["correct"]))).pack(side="left", pady=4)
            ttk.Button(self.judge_frame, text="改判：对",
                       command=lambda: self.judge(True)).pack(side="left", padx=8, pady=4)
            ttk.Button(self.judge_frame, text="改判：错",
                       command=lambda: self.judge(False)).pack(side="left", pady=4)
            return

        ok = normalize_answer(typed) == normalize_answer(question["answer"])
        self._finish(ok)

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
        ttk.Button(self.judge_frame, text="下一题", command=self._next).pack(side="left", pady=4)

    def _next(self):
        self.position += 1
        self._show_question()


# ================================================================ 模拟卷
class PaperDialog(tk.Toplevel):
    """选范围、填总题数和各题型占比，实时显示会出几道。"""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.book = app.book
        self.title("出模拟卷")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.grab_set()

        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", expand=True, padx=18, pady=14)

        row = tk.Frame(wrap, bg=BG)
        row.pack(fill="x")
        tk.Label(row, text="范围", bg=BG, font=FONT).pack(side="left")
        self.chapter_box = ttk.Combobox(row, state="readonly", width=18, font=FONT)
        self.chapter_box.pack(side="left", padx=6)
        tk.Label(row, text="总题数", bg=BG, font=FONT).pack(side="left", padx=(16, 0))
        self.total_var = tk.StringVar(value="10")
        self.total_var.trace_add("write", lambda *_a: self._preview())
        ttk.Spinbox(row, from_=1, to=50, width=4, font=FONT,
                    textvariable=self.total_var).pack(side="left", padx=6)

        tk.Label(wrap, text="占比按题量算：填空 30% + 总题数 10 → 出 3 道填空",
                 bg=BG, fg=MUTED, font=FONT_SMALL).pack(anchor="w", pady=(8, 0))

        self.rows = tk.Frame(wrap, bg=BG)
        self.rows.pack(fill="x", pady=(8, 4))

        self.summary = tk.Label(wrap, text="", bg=BG, fg=MUTED, font=FONT_SMALL,
                                anchor="w", justify="left", wraplength=470)
        self.summary.pack(fill="x")

        buttons = tk.Frame(wrap, bg=BG)
        buttons.pack(fill="x", pady=(12, 0))
        self.ok_btn = ttk.Button(buttons, text="生成", command=self._generate)
        self.ok_btn.pack(side="right")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="right", padx=8)

        values = ["全部章节"]
        if self.book:
            values += [r["chapter"] or "未分章" for r in db.exercise_chapters(self.book["id"])]
        self.chapter_box.configure(values=values)
        self.chapter_box.current(0)
        self.chapter_box.bind("<<ComboboxSelected>>", lambda _e: self._build_rows())

        self.ratio_vars = {}
        self._build_rows()

    # ------------------------------------------------
    def _chapter(self):
        value = self.chapter_box.get()
        return None if value in ("", "全部章节") else value

    def _total(self):
        try:
            return min(50, max(1, int(float(self.total_var.get() or 10))))
        except ValueError:
            return 10

    def _build_rows(self):
        for child in self.rows.winfo_children():
            child.destroy()
        self.ratio_vars = {}

        stocks = paper.types_with_stock(self.book["id"], self._chapter())
        if not stocks:
            tk.Label(self.rows, text="这个范围还没有题目。", bg=BG, font=FONT).pack(anchor="w")
            self.ok_btn.configure(state="disabled")
            self.summary.configure(text="")
            return

        self.ok_btn.configure(state="normal")
        share = 100 // len(stocks)
        for index, (qtype, stock) in enumerate(stocks):
            line = tk.Frame(self.rows, bg=BG)
            line.pack(fill="x", pady=2)
            tk.Label(line, text=f"{paper.title_of(qtype)}（题库 {stock} 道）", bg=BG,
                     font=FONT, width=20, anchor="w").pack(side="left")
            value = 100 - share * (len(stocks) - 1) if index == 0 else share
            var = tk.StringVar(value=str(value))
            var.trace_add("write", lambda *_a: self._preview())
            ttk.Spinbox(line, from_=0, to=100, width=5, font=FONT,
                        textvariable=var).pack(side="left", padx=6)
            tk.Label(line, text="%", bg=BG, font=FONT).pack(side="left")
            estimate = tk.Label(line, text="", bg=BG, fg=MUTED, font=FONT_SMALL)
            estimate.pack(side="left", padx=10)
            self.ratio_vars[qtype] = (var, estimate)
        self._preview()

    def _ratios(self):
        ratios = {}
        for qtype, (var, _estimate) in self.ratio_vars.items():
            try:
                ratios[qtype] = max(0, int(float(var.get() or 0)))
            except ValueError:
                ratios[qtype] = 0
        return ratios

    def _preview(self):
        if not self.ratio_vars:
            return
        stock = dict(paper.types_with_stock(self.book["id"], self._chapter()))
        counts, notes = paper.allocate(self._ratios(), self._total(), stock)
        for qtype, (_var, estimate) in self.ratio_vars.items():
            estimate.configure(text=f"→ {counts[qtype]} 道")
        parts = [f"{paper.title_of(q)} {n} 道" for q, n in counts.items() if n]
        text = f"合计 {sum(counts.values())} 题：" + "、".join(parts) if parts else "这样分不出题来，检查一下占比"
        if notes:
            text += "\n" + "；".join(note.rstrip("。") for note in notes)
        self.summary.configure(text=text)

    def _generate(self):
        if not self.ratio_vars:
            return
        result = paper.generate(self.book["id"], self._total(), self._ratios(),
                                chapter=self._chapter())
        if result["total"] == 0:
            messagebox.showinfo("出不了卷", "这个配置下没有可用的题，调一下占比或换个章节。", parent=self)
            return
        PaperWindow(self.master, result, self.book, self._chapter())
        self.destroy()


class PaperWindow(tk.Toplevel):
    """模拟卷预览，可以存成 Markdown 打印。"""

    def __init__(self, master, data, book, chapter=None):
        super().__init__(master)
        self.book = book
        self.title(f"模拟卷预览 · {book['book_name']}")
        self.geometry("880x720")
        self.configure(bg=BG)

        minutes = max(20, round(data["total"] * 6 / 5) * 5)
        self.content = paper.to_markdown(data, book["book_code"], book["book_name"],
                                         chapter=chapter, minutes=minutes)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=10)
        text = read_only_text(body, height=28, bg="#ffffff")
        text.configure(highlightthickness=1, highlightbackground="#e5e8ed")
        text.pack(side="left", fill="both", expand=True)
        bar = ttk.Scrollbar(body, command=text.yview)
        bar.pack(side="right", fill="y")
        text.configure(yscrollcommand=bar.set)
        set_text(text, self.content)

        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Button(buttons, text="保存为 Markdown…", command=self.save).pack(side="left")
        ttk.Button(buttons, text="关闭", command=self.destroy).pack(side="right")
        tk.Label(buttons, text=f"共 {data['total']} 题，满分 {data['full_score']} 分，"
                               f"建议 {minutes} 分钟", bg=BG, fg=MUTED,
                 font=FONT_SMALL).pack(side="left", padx=10)

    def save(self):
        data_dir = Path(__file__).resolve().parent / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self, title="保存模拟卷",
            initialdir=str(data_dir),
            initialfile=paper.default_filename(self.book["book_code"]),
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("文本文件", "*.txt")],
        )
        if not path:
            return
        Path(path).write_text(self.content, encoding="utf-8")
        messagebox.showinfo("已保存", f"已保存到：\n{path}", parent=self)


# ================================================================ 编辑知识点
class EditPointDialog(tk.Toplevel):
    """改一条知识点的章节、正文、重点标记。切分总有切歪的时候，得能手动修。"""

    def __init__(self, master, app, kp, on_saved=None):
        super().__init__(master)
        self.app = app
        self.kp = kp
        self.on_saved = on_saved
        self.title("编辑知识点")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.grab_set()

        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", expand=True, padx=18, pady=14)

        head = tk.Frame(wrap, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="章节", bg=BG, font=FONT).pack(side="left")
        chapters = [row["chapter"] or "未分章" for row in db.chapters_of(self.app.book["id"])]
        self.chapter_var = tk.StringVar(value=kp["chapter"] or "未分章")
        ttk.Combobox(head, textvariable=self.chapter_var, values=chapters, width=24,
                     font=FONT).pack(side="left", padx=6)
        tk.Label(head, text=f"来源：{page_text(kp)}", bg=BG, fg=MUTED,
                 font=FONT_SMALL).pack(side="left", padx=8)

        self.key_var = tk.IntVar(value=1 if kp["is_key"] else 0)
        tk.Checkbutton(head, text="标记为重点", variable=self.key_var, bg=BG,
                       font=FONT, activebackground=BG).pack(side="right")

        tk.Label(wrap, text="正文", bg=BG, font=FONT).pack(anchor="w", pady=(12, 2))
        self.body = tk.Text(wrap, height=12, width=66, font=FONT, wrap="word",
                            relief="flat", padx=8, pady=6,
                            highlightthickness=1, highlightbackground="#dfe3e8")
        self.body.pack(fill="both", expand=True)
        self.body.insert("1.0", kp["content"])

        buttons = tk.Frame(wrap, bg=BG)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="保存", command=self.save).pack(side="right")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="right", padx=8)

    def save(self):
        content = self.body.get("1.0", "end").strip()
        if len(content) < 5:
            messagebox.showwarning("太短了", "正文至少要有 5 个字。", parent=self)
            return
        chapter = self.chapter_var.get().strip() or "未分章"
        db.update_knowledge(self.kp["id"], chapter=chapter, content=content,
                            is_key=self.key_var.get())
        self.destroy()
        if self.on_saved:
            self.on_saved()
        self.app.refresh_all()


# ================================================================ 录入习题
class AddExerciseDialog(tk.Toplevel):
    """补录一道题。填空 / 选择 / 简答 / 判断都在这里录。"""

    TYPES = ["简答", "填空", "选择", "判断"]

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.book = app.book
        self.title("录入习题")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.grab_set()

        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", expand=True, padx=18, pady=14)

        head = tk.Frame(wrap, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="章节", bg=BG, font=FONT).pack(side="left")
        chapters = [row["chapter"] or "未分章" for row in db.chapters_of(self.book["id"])]
        self.chapter_var = tk.StringVar(value=chapters[0] if chapters else "")
        chapter_box = ttk.Combobox(head, textvariable=self.chapter_var, values=chapters,
                                   width=22, font=FONT)
        chapter_box.pack(side="left", padx=6)
        tk.Label(head, text="也可以直接输入新章节名", bg=BG, fg=MUTED,
                 font=FONT_SMALL).pack(side="left", padx=4)

        tk.Label(head, text="题型", bg=BG, font=FONT).pack(side="left", padx=(16, 0))
        self.type_var = tk.StringVar(value="简答")
        ttk.Combobox(head, textvariable=self.type_var, values=self.TYPES, width=6,
                     state="readonly", font=FONT).pack(side="left", padx=6)

        tk.Label(wrap, text="题干", bg=BG, font=FONT).pack(anchor="w", pady=(12, 2))
        self.question = tk.Text(wrap, height=4, width=64, font=FONT, wrap="word",
                                relief="flat", padx=8, pady=6,
                                highlightthickness=1, highlightbackground="#dfe3e8")
        self.question.pack(fill="x")

        tk.Label(wrap, text="选项（只有选择题要填，用分号隔开，如 A．栈；B．队列）",
                 bg=BG, font=FONT).pack(anchor="w", pady=(10, 2))
        self.options = ttk.Entry(wrap, font=FONT)
        self.options.pack(fill="x")

        tk.Label(wrap, text="答案", bg=BG, font=FONT).pack(anchor="w", pady=(10, 2))
        self.answer = ttk.Entry(wrap, font=FONT)
        self.answer.pack(fill="x")

        tk.Label(wrap, text="解析（可留空）", bg=BG, font=FONT).pack(anchor="w", pady=(10, 2))
        self.explanation = ttk.Entry(wrap, font=FONT)
        self.explanation.pack(fill="x")

        buttons = tk.Frame(wrap, bg=BG)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="保存", command=self.save).pack(side="right")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="right", padx=8)

    def save(self):
        question = self.question.get("1.0", "end").strip()
        answer = self.answer.get().strip()
        if not question or not answer:
            messagebox.showwarning("还没填完", "题干和答案都得有。", parent=self)
            return
        db.add_exercise(
            self.book["id"], question, answer,
            chapter=self.chapter_var.get().strip(),
            qtype=self.type_var.get(),
            options=self.options.get().strip(),
            explanation=self.explanation.get().strip(),
        )
        self.app.tab_quiz.refresh()
        self.app.tab_stats.refresh()
        messagebox.showinfo("已保存", "这道题已经进题库，可以直接抽到它了。", parent=self)
        self.destroy()


# ================================================================ 错题本
class WrongBookWindow(tk.Toplevel):
    """最后一次作答仍然错的题。"""

    def __init__(self, master, quiz_tab):
        super().__init__(master)
        self.quiz = quiz_tab
        self.app = quiz_tab.app
        self.book = self.app.book
        self.rows = []
        self.title("错题本")
        self.geometry("880x600")
        self.configure(bg=BG)

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=14, pady=(12, 4))
        self.count_label = tk.Label(top, text="", bg=BG, font=FONT_TITLE)
        self.count_label.pack(side="left")
        tk.Label(top, text="双击一条看答案，或者点「重做这些题」再练一遍",
                 bg=BG, fg=MUTED, font=FONT_SMALL).pack(side="left", padx=10)

        columns = ("chapter", "qtype", "question", "time")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=8)
        for key, title, width in (
            ("chapter", "章节", 170),
            ("qtype", "题型", 70),
            ("question", "题干", 480),
            ("time", "上次作答", 130),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center" if key != "question" else "w")
        self.tree.pack(fill="both", expand=False, padx=14, pady=6)
        self.tree.bind("<<TreeviewSelect>>", self._show)

        self.detail = read_only_text(self, height=9, bg="#ffffff")
        self.detail.configure(highlightthickness=1, highlightbackground="#e5e8ed")
        self.detail.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(buttons, text="重做这些题", command=self.redo).pack(side="left")
        ttk.Button(buttons, text="关闭", command=self.destroy).pack(side="right")

        self.reload()

    def reload(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.rows = list(db.wrong_book(self.book["id"], limit=100))
        self.count_label.configure(text=f"错题 {len(self.rows)} 道")
        if not self.rows:
            set_text(self.detail, "错题本还是空的。做错的题会自动进来，答对一次就移出去。")
            return
        for row in self.rows:
            self.tree.insert("", "end", values=(
                row["chapter"] or "未分章", row["qtype"],
                row["question"].replace("\n", " ")[:40],
                (row["last_time"] or "")[:16],
            ))
        self.tree.selection_set(self.tree.get_children()[0])

    def _current(self):
        selection = self.tree.selection()
        if not selection:
            return None
        index = self.tree.index(selection[0])
        return self.rows[index] if index < len(self.rows) else None

    def _show(self, _event=None):
        row = self._current()
        if not row:
            return
        lines = [f"[{row['chapter'] or '未分章'}] {row['qtype']}", "", row["question"], ""]
        if row["options"]:
            lines.append("选项：" + row["options"])
        lines += [f"你的答案：{row['user_answer'] or '（空）'}", f"正确答案：{row['answer']}"]
        if row["explanation"]:
            lines.append(f"解析：{row['explanation']}")
        set_text(self.detail, "\n".join(lines))

    def redo(self):
        if not self.rows:
            messagebox.showinfo("没有错题", "错题本是空的，先去做几道。", parent=self)
            return
        self.quiz.questions = list(self.rows)
        self.quiz.position = 0
        self.quiz.correct = 0
        self.quiz.wrong = 0
        self.quiz._show_question()
        self.quiz.progress_label.configure(
            text=f"错题重做　第 1 / {len(self.quiz.questions)} 题")
        self.destroy()
        self.app.notebook.select(self.quiz)


# ================================================================ 复习重点
class FocusTab(ttk.Frame):
    """按章节看重点分布，导出成 Markdown 提纲。"""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.rows = []

        top = tk.Frame(self)
        top.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(top, text="左边选一章，右边按重点分排好；也可以直接导出整份提纲。",
                 font=FONT, bg=BG).pack(side="left")
        ttk.Button(top, text="导出提纲…", command=self.export).pack(side="right")

        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=14, pady=8)

        left = tk.Frame(body, width=520)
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
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._show)

        right = tk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        # 中文长句没有空格，按词换行会把整段挤到下一行，这里按字换行
        self.detail = read_only_text(right, height=14, wrap="char")
        self.detail.pack(fill="both", expand=True)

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
        if not ranked:
            set_text(self.detail, "这一章没有内容。")
            return
        lines = [f"{chapter}　共 {len(ranked)} 条，按重点分排序", ""]
        for index, (score, detail, kp) in enumerate(ranked, start=1):
            mark = "★ " if kp["is_key"] else ""
            page = f"　〔第 {kp['page_no']} 页〕" if kp["page_no"] else ""
            lines.append(f"{index}. {mark}{kp['content']}{page}")
            tail = f"　　重点分 {score}"
            if detail:
                tail += f"｜信号：{'、'.join(detail)}"
            lines.append(tail)
            lines.append("")
        set_text(self.detail, "\n".join(lines))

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

        head = tk.Frame(self)
        head.pack(fill="x", padx=14, pady=(14, 6))
        self.summary = tk.Label(head, text="", font=FONT_TITLE, bg=BG, anchor="w", justify="left")
        self.summary.pack(side="left")

        self.load_label = tk.Label(self, text="", fg=MUTED, bg=BG, font=FONT_SMALL,
                                   anchor="w", justify="left")
        self.load_label.pack(fill="x", padx=16)

        columns = ("chapter", "total", "correct", "rate")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=12)
        for key, title, width in (
            ("chapter", "章节", 320),
            ("total", "做题数", 90),
            ("correct", "正确", 90),
            ("rate", "正确率", 100),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center" if key != "chapter" else "w")
        self.tree.pack(fill="both", expand=True, padx=14, pady=10)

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