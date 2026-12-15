# -*- coding: utf-8 -*-
"""
dialogs.py —— 六个弹窗

出模拟卷、看卷子、编辑知识点、录入习题、错题本、题库管理。
它们都是 tk.Toplevel，不依赖主窗口的页签，独立成文件方便单独看。
"""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import config
import db
import grading
import outline
import paper
from console import normalize_answer
from flows import page_text
from ui_widgets import (
    BG, BLUE, BORDER, CARD, FONT, FONT_BIG, FONT_SMALL, FONT_TITLE,
    GREEN, MUTED, ORANGE, RED, hline, read_only_text, set_text,
)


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
        self.ok_btn = ttk.Button(buttons, text="生成", style="Primary.TButton",
                                 command=self._generate)
        self.ok_btn.pack(side="right")
        ttk.Button(buttons, text="取消", style="Ghost.TButton",
                   command=self.destroy).pack(side="right", padx=8)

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

        self.data = data
        self.chapter = chapter
        minutes = max(20, round(data["total"] * 6 / 5) * 5)
        self.minutes = minutes
        self.content = paper.to_markdown(data, book["book_code"], book["book_name"],
                                         chapter=chapter, minutes=minutes)
        self.image_count = sum(1 for _q, picks in data["sections"] for e in picks
                               if e["image"])
        if self.image_count:
            self.content += (f"\n\n> 这套卷子里有 {self.image_count} 道题带配图，"
                             "保存后会放在旁边的图片文件夹里，Markdown 打开就能看到。")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=10)
        text = read_only_text(body, height=28, bg=CARD)
        text.configure(highlightthickness=1, highlightbackground=BORDER)
        text.pack(side="left", fill="both", expand=True)
        bar = ttk.Scrollbar(body, command=text.yview)
        bar.pack(side="right", fill="y")
        text.configure(yscrollcommand=bar.set)
        set_text(text, self.content)

        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Button(buttons, text="按这套卷子开考", style="Primary.TButton",
                   command=self.exam).pack(side="left")
        ttk.Button(buttons, text="保存为 Markdown…", style="Ghost.TButton",
                   command=self.save).pack(side="left", padx=8)
        ttk.Button(buttons, text="关闭", style="Primary.TButton",
                   command=self.destroy).pack(side="right")
        tk.Label(buttons, text=f"共 {data['total']} 题，满分 {data['full_score']} 分，"
                               f"建议 {minutes} 分钟", bg=BG, fg=MUTED,
                 font=FONT_SMALL).pack(side="left", padx=10)

    def exam(self):
        """把卷面直接搬进习题页开考，交完按每题分值算总分。"""
        tab = self.master
        if not hasattr(tab, "start_paper"):
            messagebox.showinfo("提示", "这个窗口是从别处打开的，先回到习题页再开考。",
                                parent=self)
            return
        tab.start_paper(self.data)
        self.destroy()
        try:
            tab.app.notebook.select(tab)
        except Exception:
            pass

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
        saved, count = paper.export_paper(
            path, self.data, self.book["book_code"], self.book["book_name"],
            chapter=self.chapter, minutes=self.minutes)
        note = f"已保存到：\n{saved}"
        if count:
            note += f"\n\n{count} 张题图已放到：{saved.parent / (saved.stem + '_图片')}"
        messagebox.showinfo("已保存", note, parent=self)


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
                            highlightthickness=1, highlightbackground=BORDER)
        self.body.pack(fill="both", expand=True)
        self.body.insert("1.0", kp["content"])

        buttons = tk.Frame(wrap, bg=BG)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="保存", style="Primary.TButton",
                   command=self.save).pack(side="right")
        ttk.Button(buttons, text="取消", style="Ghost.TButton",
                   command=self.destroy).pack(side="right", padx=8)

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


class AddExerciseDialog(tk.Toplevel):
    """补录一道题。填空 / 选择 / 简答 / 判断都在这里录。"""

    TYPES = ["简答", "填空", "选择", "判断", "计算"]

    def __init__(self, master, app, exercise=None, on_saved=None):
        super().__init__(master)
        self.app = app
        self.book = app.book
        self.exercise = exercise
        self.on_saved = on_saved
        self.title("编辑习题" if exercise else "录入习题")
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
                                highlightthickness=1, highlightbackground=BORDER)
        self.question.pack(fill="x")

        tk.Label(wrap, text="选项（只有选择题要填，用分号隔开，如 A．栈；B．队列）",
                 bg=BG, font=FONT).pack(anchor="w", pady=(10, 2))
        self.options = ttk.Entry(wrap, font=FONT)
        self.options.pack(fill="x")

        # 答案和解析用多行框：简答题的答案本来就长，单行输入框会把后半截藏起来，
        # 改题的人看不到自己改的是哪一段。
        tk.Label(wrap, text="答案", bg=BG, font=FONT).pack(anchor="w", pady=(10, 2))
        self.answer = tk.Text(wrap, height=2, width=64, font=FONT, wrap="word",
                              relief="flat", padx=8, pady=6,
                              highlightthickness=1, highlightbackground=BORDER)
        self.answer.pack(fill="x")

        tk.Label(wrap, text="解析（可留空）", bg=BG, font=FONT).pack(anchor="w", pady=(10, 2))
        self.explanation = tk.Text(wrap, height=2, width=64, font=FONT, wrap="word",
                                   relief="flat", padx=8, pady=6,
                                   highlightthickness=1, highlightbackground=BORDER)
        self.explanation.pack(fill="x")

        if exercise:
            # 编辑模式：把原题填回去，改完只更新这道题，不会多出一条
            self.chapter_var.set(exercise["chapter"] or "")
            self.type_var.set(exercise["qtype"] or "简答")
            self.question.insert("1.0", exercise["question"] or "")
            self.options.insert(0, exercise["options"] or "")
            self.answer.insert("1.0", exercise["answer"] or "")
            self.explanation.insert("1.0", exercise["explanation"] or "")

        buttons = tk.Frame(wrap, bg=BG)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="保存", style="Primary.TButton",
                   command=self.save).pack(side="right")
        ttk.Button(buttons, text="取消", style="Ghost.TButton",
                   command=self.destroy).pack(side="right", padx=8)

    def save(self):
        question = self.question.get("1.0", "end").strip()
        answer = self.answer.get("1.0", "end").strip()
        if not question or not answer:
            messagebox.showwarning("还没填完", "题干和答案都得有。", parent=self)
            return
        payload = dict(
            chapter=self.chapter_var.get().strip(),
            qtype=self.type_var.get(),
            options=self.options.get().strip(),
            explanation=self.explanation.get("1.0", "end").strip(),
        )
        if self.exercise:
            db.update_exercise(self.exercise["id"], question, answer, **payload)
            tip = "改好了。配图没动，作答记录和错题状态也都保留。"
        else:
            db.add_exercise(self.book["id"], question, answer, **payload)
            tip = "这道题已经进题库，可以直接抽到它了。"
        self.app.tab_quiz.refresh()
        self.app.tab_stats.refresh()
        messagebox.showinfo("已保存", tip, parent=self)
        self.destroy()
        if self.on_saved:
            self.on_saved()


class WrongBookWindow(tk.Toplevel):
    """错题本：待攻克 / 已攻克两份列表。"""

    def __init__(self, master, quiz_tab):
        super().__init__(master)
        self.quiz = quiz_tab
        self.app = quiz_tab.app
        self.book = self.app.book
        self.rows = []
        self.pending = []
        self.mastered = []
        self.mode = "pending"
        self.title("错题本")
        self.geometry("880x600")
        self.configure(bg=BG)

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=14, pady=(12, 4))
        self.count_label = tk.Label(top, text="", bg=BG, font=FONT_TITLE)
        self.count_label.pack(side="left")
        tk.Label(top, text="双击一条看答案，或者点「重做这些题」再练一遍",
                 bg=BG, fg=MUTED, font=FONT_SMALL).pack(side="left", padx=10)
        self.mode_box = ttk.Combobox(top, state="readonly", width=10,
                                     values=["待攻克", "已攻克"])
        self.mode_box.current(0)
        self.mode_box.pack(side="right")
        self.mode_box.bind("<<ComboboxSelected>>", self._switch_mode)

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
        # 列表吃掉多出来的高度：题库几十上百道时，固定 9 行不够看
        self.tree.pack(fill="both", expand=True, padx=14, pady=6)
        self.tree.bind("<<TreeviewSelect>>", self._show)
        self.tree.bind("<Double-1>", lambda _e: self.edit())

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.detail = read_only_text(body, height=9, bg=CARD)
        self.detail.configure(highlightthickness=1, highlightbackground=BORDER)
        self.detail.pack(side="left", fill="both", expand=True)
        self.image_label = tk.Label(body, bg=CARD, fg=MUTED, font=FONT_SMALL,
                                    text="", cursor="hand2",
                                    highlightthickness=1, highlightbackground=BORDER)
        self.image_label.pack(side="right", fill="y", padx=(8, 0))
        self.image_label.bind("<Button-1>", lambda _e: self._open_image())
        self._image_path = None
        self._image_ref = None

        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(buttons, text="重做这些题", style="Primary.TButton",
                   command=self.redo).pack(side="left")
        ttk.Button(buttons, text="关闭", style="Ghost.TButton",
                   command=self.destroy).pack(side="right")

        self.reload()

    def _switch_mode(self, _event=None):
        self.mode = "mastered" if self.mode_box.get() == "已攻克" else "pending"
        self.reload()

    def reload(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.pending = list(db.wrong_book(self.book["id"], limit=100))
        self.mastered = list(db.wrong_book_mastered(self.book["id"], limit=100))
        self.rows = self.mastered if self.mode == "mastered" else self.pending
        self.count_label.configure(
            text=f"待攻克 {len(self.pending)} 道　·　已攻克 {len(self.mastered)} 道")
        self._show_image(None)
        if not self.rows:
            if self.mode == "mastered":
                set_text(self.detail, "还没有攻克的题。错题连续答对两次之后会移到这里，"
                                      "以后想回看“当时错在哪、后来怎么答对的”就来这一页。")
            else:
                set_text(self.detail, "错题本还是空的。做错的题会自动进来；"
                                      "连续答对两次才算攻克，答对一次会先标成「再对一次就移出」。")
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

    def _selected(self):
        rows = []
        for item in self.tree.selection():
            index = self.tree.index(item)
            if index < len(self.rows):
                rows.append(self.rows[index])
        return rows

    def _show(self, _event=None):
        row = self._current()
        if not row:
            return
        lines = [f"[{row['chapter'] or '未分章'}] {row['qtype']}", "", row["question"], ""]
        if row["options"]:
            lines.append("选项：" + row["options"])
        lines += [f"你的答案：{row['user_answer'] or '（空）'}", f"正确答案：{row['answer']}"]
        if self.mode == "mastered":
            lines.append(f"状态：已攻克（连续答对 2 次，共作答 {row['tries']} 次），"
                         "保留在这里当历史记录")
        elif row["last_ok"]:
            lines.append("状态：上次答对了，再连续答对 1 次就移出错题本")
        else:
            lines.append("状态：上次答错，做对后还要再对一次才算攻克")
        if row["explanation"]:
            lines.append(f"解析：{row['explanation']}")
        set_text(self.detail, "\n".join(lines))
        self._show_image(row["image"])

    def _show_image(self, rel_path):
        """错题配图放在详情右边，点一下看原图；没有图就把那一栏收起来。"""
        self._image_path = None
        self._image_ref = None
        self.image_label.configure(image="", text="", width=0)
        self.image_label.pack_forget()
        if not rel_path:
            return
        path = Path(db.DB_PATH).parent / rel_path
        if not path.exists():
            return
        try:
            from PIL import Image, ImageTk
            image = Image.open(path)
            image.thumbnail((300, 240))
            photo = ImageTk.PhotoImage(image)
        except Exception:
            return
        self._image_path = path
        self._image_ref = photo
        self.image_label.configure(image=photo, text="点图看大图", compound="top",
                                   width=310)
        self.image_label.pack(side="right", fill="y", padx=(8, 0))

    def _open_image(self):
        if not self._image_path:
            return
        try:
            import os
            os.startfile(str(self._image_path))
        except Exception:
            pass

    def redo(self):
        if not self.rows:
            title = "没有已攻克的题" if self.mode == "mastered" else "没有错题"
            messagebox.showinfo(title, "这一页还是空的，先去做几道。", parent=self)
            return
        self.quiz.questions = list(self.rows)
        self.quiz.position = 0
        self.quiz.correct = 0
        self.quiz.wrong = 0
        self.quiz._show_question()
        label = "已攻克重做" if self.mode == "mastered" else "错题重做"
        self.quiz.progress_label.configure(
            text=f"{label}　第 1 / {len(self.quiz.questions)} 题")
        self.destroy()
        self.app.notebook.select(self.quiz)


class BankWindow(tk.Toplevel):
    """题库管理：搜题、看原题和答案、改题、改章节、批量删。

    抽题抽歪了、批量导入带进来一条废题、章节被切成一串乱码，都得有个地方收拾。
    改题走的是原地更新，作答记录和错题状态都保留，不会因为改个错别字把统计洗掉。
    """

    def __init__(self, master, app, quiz_tab):
        super().__init__(master)
        self.app = app
        self.quiz = quiz_tab
        self.rows = []
        self.title("题库管理")
        self.geometry("940x680")
        self.configure(bg=BG)

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(top, text="搜索", bg=BG, font=FONT).pack(side="left")
        self.keyword = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.keyword, width=26, font=FONT)
        entry.pack(side="left", padx=6)
        entry.bind("<Return>", lambda _e: self.reload())
        self.keyword.trace_add("write", lambda *_a: self.reload())
        tk.Label(top, text="章节", bg=BG, font=FONT).pack(side="left", padx=(8, 0))
        self.chapter_box = ttk.Combobox(top, state="readonly", width=20, font=FONT)
        self.chapter_box.pack(side="left", padx=6)
        self.chapter_box.bind("<<ComboboxSelected>>", lambda _e: self.reload())
        self.count_label = tk.Label(top, text="", bg=BG, fg=MUTED, font=FONT_SMALL)
        self.count_label.pack(side="right")

        columns = ("chapter", "qtype", "question", "image")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=9,
                                  selectmode="extended")
        for key, title, width in (
            ("chapter", "章节", 170),
            ("qtype", "题型", 70),
            ("question", "题干", 500),
            ("image", "配图", 60),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="center" if key != "question" else "w")
        # 列表吃掉多出来的高度：题库几十上百道时，固定 9 行不够看
        self.tree.pack(fill="both", expand=True, padx=14, pady=6)
        self.tree.bind("<<TreeviewSelect>>", self._show)

        self.detail = read_only_text(self, height=8, bg=CARD)
        self.detail.configure(highlightthickness=1, highlightbackground=BORDER)
        self.detail.pack(fill="x", expand=False, padx=14, pady=(0, 8))

        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(buttons, text="编辑…", style="Ghost.TButton",
                   command=self.edit).pack(side="left")
        ttk.Button(buttons, text="改章节…", style="Ghost.TButton",
                   command=self.edit_chapter).pack(side="left", padx=8)
        ttk.Button(buttons, text="删除选中", style="Ghost.TButton",
                   command=self.delete).pack(side="left")
        ttk.Button(buttons, text="关闭", style="Primary.TButton",
                   command=self.destroy).pack(side="right")
        tk.Label(buttons, text="Ctrl / Shift 多选，双击一行改题；删除连作答记录一起清，不能撤销。",
                 bg=BG, fg=MUTED, font=FONT_SMALL).pack(side="left", padx=10)

        self.reload()

    def _chapter(self):
        value = self.chapter_box.get()
        return None if value in ("", "全部章节") else value

    def reload(self):
        book = self.app.book
        if not book:
            return
        chapters = [row["chapter"] or "未分章" for row in db.exercise_chapters(book["id"])]
        keep = self.chapter_box.get()
        self.chapter_box.configure(values=["全部章节"] + chapters)
        self.chapter_box.set(keep if keep in chapters or keep == "全部章节" else "全部章节")

        rows = db.list_exercises(book["id"], self._chapter())
        word = self.keyword.get().strip().lower()
        if word:
            rows = [row for row in rows
                    if word in (row["question"] or "").lower()
                    or word in (row["answer"] or "").lower()]
        self.rows = list(rows)

        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in self.rows:
            self.tree.insert("", "end", values=(
                row["chapter"] or "未分章", row["qtype"],
                row["question"].replace("\n", " ")[:44],
                "有" if (row["image"] or "").strip() else "",
            ))
        self.count_label.configure(text=f"共 {len(self.rows)} 道")
        if self.rows:
            self.tree.selection_set(self.tree.get_children()[0])
        else:
            set_text(self.detail, "没有匹配的题。换个关键词，或者把章节切回「全部章节」。")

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
        lines += [f"答案：{row['answer']}"]
        if row["explanation"]:
            lines.append(f"解析：{row['explanation']}")
        if (row["image"] or "").strip():
            lines.append("配图：有（做题时显示在题干下面）")
        set_text(self.detail, "\n".join(lines))

    def edit(self):
        row = self._current()
        if not row:
            return
        AddExerciseDialog(self, self.app, exercise=row, on_saved=self.reload)

    def edit_chapter(self):
        row = self._current()
        if not row:
            return
        new = simpledialog.askstring(
            "改章节", "这道题放到哪一章？留空就是「未分章」。",
            initialvalue=row["chapter"] or "", parent=self)
        if new is None:
            return
        db.update_exercise_chapter(row["id"], new.strip())
        self.reload()
        if hasattr(self.quiz, "refresh"):
            self.quiz.refresh()

    def delete(self):
        picks = self._selected()
        if not picks:
            return
        if len(picks) == 1:
            detail = f"确定删掉这道题？\n\n{picks[0]['question'][:80]}"
        else:
            detail = f"确定删掉选中的 {len(picks)} 道题？"
        if not messagebox.askyesno(
                "删除题目",
                detail + "\n\n作答记录和错题历史也会一起删掉，不能撤销。", parent=self):
            return
        for row in picks:
            db.delete_exercise(row["id"])
        self.reload()
        if hasattr(self.quiz, "refresh"):
            self.quiz.refresh()
        if hasattr(self.app, "tab_stats"):
            self.app.tab_stats.refresh()
