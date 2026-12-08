# -*- coding: utf-8 -*-
"""
main.py —— 课程复习助手 · 主程序

运行方式：
    python main.py           进入交互菜单
    python main.py demo      直接导入内置演示数据后进入菜单

功能地图：
    1  教材管理      用教材编号定位一本书，期末换书就换编号
    2  资料导入      把课件 / 笔记切成知识点存进本地库
    3  知识点检索    输入关键词，从自己的课件里找原文，不靠 AI 瞎猜
    4  复习重点      按「定义 / 结论 / 复杂度 / 区别」这类信号词排重点，可导出提纲
    5  习题练习      录入题目、随机抽题、自动判分、错题本
    6  学习统计      各章正确率，找出薄弱章节
    7  AI 增强       可选，未配置密钥也能正常用其它功能
"""

import json
import re
import sys
from pathlib import Path

import ai_helper
import config
import db
import demo_data
import file_parser
import search

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "data" / "state.json"

current_book_code = None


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


# ================================================================ 状态（当前教材）
def load_state():
    global current_book_code
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        current_book_code = data.get("book_code")
    except Exception:
        current_book_code = None


def save_state():
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(
        json.dumps({"book_code": current_book_code}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def switch_book(book_code):
    global current_book_code
    current_book_code = book_code
    save_state()


def get_current_book():
    if not current_book_code:
        return None
    return db.get_textbook(current_book_code)


def require_book():
    """拿到当前教材；没有就让用户选，一本都没有时引导导入演示数据。"""
    book = get_current_book()
    if book:
        return book

    books = db.list_textbooks()
    if not books:
        print("\n当前还没有任何教材。")
        print("可以直接导入内置演示数据（《数据结构》，六章知识点 + 14 道习题）看效果。")
        if confirm("现在导入演示数据吗？(y/n) "):
            _, message = demo_data.load_demo()
            print(message)
            demo_book = db.get_textbook(demo_data.BOOK_CODE)
            if demo_book:
                switch_book(demo_book["book_code"])
                return demo_book
            return None
        print("那就先到【1 教材管理】里新增一本教材吧。")
        return None

    # 只有一本教材时自动选中，少按一次键
    if len(books) == 1:
        switch_book(books[0]["book_code"])
        return get_current_book()

    print("\n请选择要操作的教材：")
    for index, item in enumerate(books, start=1):
        print(f"  {index}. [{item['book_code']}] {item['book_name']}"
              f"  知识点 {item['kp_count']} 条 / 习题 {item['ex_count']} 道")
    choice = ask("输入序号：")
    if not choice or not choice.isdigit():
        return None
    index = int(choice)
    if 1 <= index <= len(books):
        switch_book(books[index - 1]["book_code"])
        return get_current_book()
    return None


# ================================================================ 1 教材管理
def menu_textbook():
    while True:
        title("1. 教材与课程管理")
        books = db.list_textbooks()
        if books:
            print("现有教材：")
            for item in books:
                flag = " ← 当前" if item["book_code"] == current_book_code else ""
                print(f"  [{item['book_code']}] {item['book_name']}"
                      f"　知识点 {item['kp_count']} 条 / 习题 {item['ex_count']} 道{flag}")
        else:
            print("（还没有教材）")
        line()
        print("  1. 新增教材")
        print("  2. 按编号查询教材")
        print("  3. 切换当前教材")
        print("  4. 修改教材信息")
        print("  5. 删除教材（知识点与习题一并删除）")
        print("  6. 导入内置演示数据")
        print("  0. 返回主菜单")

        choice = ask("\n请选择：")
        if choice is None or choice == "0":
            return

        if choice == "1":
            add_textbook_flow()
        elif choice == "2":
            query_textbook_flow()
        elif choice == "3":
            switch_book_flow()
        elif choice == "4":
            update_textbook_flow()
        elif choice == "5":
            delete_textbook_flow()
        elif choice == "6":
            force = confirm("如果已存在会先清空，确定导入？(y/n) ")
            _, message = demo_data.load_demo(force=force)
            print(message)
            book = db.get_textbook(demo_data.BOOK_CODE)
            if book:
                switch_book(book["book_code"])
                print(f"已切换当前教材为 {book['book_code']}")
            pause()
        else:
            print("没有这个选项。")


def add_textbook_flow():
    print()
    code = ask("教材编号（如 DS-001，期末换书靠它定位）：")
    if not code:
        print("编号不能为空。")
        return
    name = ask("教材名称：")
    if not name:
        print("名称不能为空。")
        return
    author = ask("作者（可留空）：") or ""
    course = ask("所属课程（可留空）：") or ""
    if db.add_textbook(code, name, author, course):
        print(f"已新增教材 {code} 《{name}》")
        switch_book(code)
        print("并已设为当前教材。")
    else:
        print("该教材编号已存在，请换一个。")


def query_textbook_flow():
    print()
    code = ask("输入教材编号：")
    if not code:
        return
    book = db.get_textbook(code)
    if not book:
        print("没有找到这本教材。")
        return
    print(f"\n编号：{book['book_code']}")
    print(f"名称：{book['book_name']}")
    print(f"作者：{book['author'] or '未填写'}")
    print(f"课程：{book['course_name'] or '未填写'}")
    print(f"录入时间：{book['created_at']}")

    chapters = db.chapters_of(book["id"])
    if chapters:
        print("\n章节分布：")
        for row in chapters:
            print(f"  {row['chapter']}：{row['cnt']} 条")
    else:
        print("\n这本教材还没有导入知识点。")
    pause()


def switch_book_flow():
    print()
    code = ask("要切换到哪个教材编号：")
    if not code:
        return
    book = db.get_textbook(code)
    if not book:
        print("没有找到这本教材。")
        return
    switch_book(book["book_code"])
    print(f"当前教材已切换为 [{book['book_code']}] 《{book['book_name']}》")


def update_textbook_flow():
    print()
    code = ask("要修改哪本教材（输入编号）：")
    if not code:
        return
    book = db.get_textbook(code)
    if not book:
        print("没有找到这本教材。")
        return
    print(f"当前名称：{book['book_name']}（留空表示不修改）")
    name = ask("新名称：")
    author = ask(f"新作者（当前 {book['author'] or '空'}）：")
    course = ask(f"新课程（当前 {book['course_name'] or '空'}）：")

    fields = {}
    if name:
        fields["book_name"] = name
    if author:
        fields["author"] = author
    if course:
        fields["course_name"] = course
    if not fields:
        print("没有做任何修改。")
        return
    print("已更新。" if db.update_textbook(code, **fields) else "更新失败。")


def delete_textbook_flow():
    print()
    code = ask("要删除哪本教材（输入编号）：")
    if not code:
        return
    book = db.get_textbook(code)
    if not book:
        print("没有找到这本教材。")
        return
    print(f"将删除《{book['book_name']}》以及它的全部知识点和习题，操作不可恢复。")
    if not confirm("确认删除？(y/n) "):
        print("已取消。")
        return
    ok = db.delete_textbook(code)
    if ok and current_book_code == code:
        switch_book(None)
    print("已删除。" if ok else "删除失败。")


# ================================================================ 2 资料导入
def menu_import():
    book = require_book()
    if not book:
        return

    while True:
        title(f"2. 资料导入　当前教材：[{book['book_code']}] 《{book['book_name']}》")
        print("  1. 导入单个文件（txt / md / pdf / pptx）")
        print("  2. 批量导入整个文件夹")
        print("  3. 手动粘贴一段文字")
        print("  4. 查看已导入资料")
        print("  0. 返回主菜单")

        choice = ask("\n请选择：")
        if choice is None or choice == "0":
            return
        if choice == "1":
            import_file_flow(book)
        elif choice == "2":
            import_folder_flow(book)
        elif choice == "3":
            import_manual_flow(book)
        elif choice == "4":
            show_materials(book)
        else:
            print("没有这个选项。")


def _save_points(book, points, source_name):
    """把切好的知识点写库，返回条数。"""
    rows = [(book["id"], chapter, content, source_name, 0) for chapter, content in points]
    return db.add_knowledge_bulk(rows)


def import_file_flow(book):
    print("\n支持格式：txt / md / pdf / pptx")
    print("提示：可以直接把文件拖进这个窗口，路径会自动填进来。")
    raw = ask("文件路径：")
    if not raw:
        return
    path = Path(clean_path(raw))
    if not path.exists():
        print(f"文件不存在：{path}")
        return

    print("正在解析…")
    points, message = file_parser.parse_file_to_points(path)
    print(message)
    if not points:
        print("没有切出有效内容。PDF / PPT 如果是纯图片，需要先做文字识别。")
        return

    print(f"\n预览前 3 条：")
    for chapter, content in points[:3]:
        print(f"  · [{chapter}] {content[:60]}…")
    if not confirm(f"\n共 {len(points)} 条，确认导入？(y/n) "):
        print("已取消。")
        return
    count = _save_points(book, points, path.name)
    print(f"已导入 {count} 条知识点，来源标记为 {path.name}。")


def import_folder_flow(book):
    print("\n把一个文件夹里的课件一次性导入。")
    raw = ask("文件夹路径：")
    if not raw:
        return
    folder = Path(clean_path(raw))
    if not folder.is_dir():
        print(f"这不是一个文件夹：{folder}")
        return

    suffixes = file_parser.TEXT_SUFFIXES | file_parser.PDF_SUFFIXES | file_parser.PPT_SUFFIXES
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in suffixes)
    if not files:
        print("这个文件夹里没有被支持的文件。")
        return

    print(f"找到 {len(files)} 个可导入文件：")
    for item in files:
        print(f"  · {item.name}")
    if not confirm("确认全部导入？(y/n) "):
        print("已取消。")
        return

    total = 0
    for item in files:
        points, message = file_parser.parse_file_to_points(item)
        if points:
            total += _save_points(book, points, item.name)
            print(f"  {item.name}：{len(points)} 条")
        else:
            print(f"  {item.name}：跳过（{message}）")
    print(f"\n合计导入 {total} 条知识点。")


def import_manual_flow(book):
    print("\n直接粘贴一段课件文字，粘贴完输入单独一行 END 结束。")
    chapter = ask("这段内容属于哪一章（如 第2章 栈与队列，可留空）：") or "未分章"
    print("开始输入（单独一行 END 结束）：")
    lines = []
    while True:
        row = ask("")
        if row is None or row.strip() == "END":
            break
        lines.append(row)
    text = "\n".join(lines)
    if not text.strip():
        print("没有输入内容。")
        return

    points = [(chapter, chunk) for chunk in [line for line in text.split("\n") if line.strip()]]
    if not confirm(f"将保存 {len(points)} 条，确认？(y/n) "):
        print("已取消。")
        return
    count = _save_points(book, points, "手动录入")
    print(f"已保存 {count} 条。")


def show_materials(book):
    print()
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("这本教材还没有任何知识点，先用上面几种方式导入吧。")
        return

    sources = {}
    for row in rows:
        sources[row["source_file"] or "未知来源"] = sources.get(row["source_file"] or "未知来源", 0) + 1
    print(f"共 {len(rows)} 条知识点，来自 {len(sources)} 个来源：")
    for name, count in sources.items():
        print(f"  · {name}：{count} 条")

    print("\n章节分布：")
    for row in db.chapters_of(book["id"]):
        print(f"  {row['chapter']}：{row['cnt']} 条")
    pause()


# ================================================================ 3 知识点检索
def menu_search():
    book = require_book()
    if not book:
        return

    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n这本教材还没有知识点，请先到【2 资料导入】导入课件。")
        return

    while True:
        title(f"3. 知识点检索　当前教材：[{book['book_code']}] 《{book['book_name']}》")
        print(f"可检索范围：{len(rows)} 条知识点")
        print("输入关键词即可，多个词用空格分开会更准，例如：快速排序 稳定性（直接回车返回）")
        query = ask("\n关键词：")
        if not query:
            return
        if query == "0":
            return

        results = search.search(rows, query, top_k=config.SEARCH_TOP_K)
        if not results:
            print(f"没有找到和「{query}」相关的内容。")
            print("建议：换一个更短的词，或者确认这部分内容是否已经导入。")
            continue

        print(f"\n找到 {len(results)} 条相关结果：\n")
        for index, (score, coverage, kp) in enumerate(results, start=1):
            flag = "★重点" if kp["is_key"] else "　　　"
            print(f"[{index}] {flag}  匹配度 {score:.1f}　命中率 {coverage*100:.0f}%")
            print(f"    章节：{kp['chapter'] or '未分章'}"
                  f"　来源：{kp['source_file'] or '未知'}")
            body = search.highlight(kp["content"], query, limit=160)
            print(f"    内容：{body}")

        action = ask("\n输入序号看全文 / 输入 AI 让模型基于这些原文讲解 / 回车继续：")
        if not action:
            continue
        if action.lower() == "ai":
            ask_ai_explain(query, results)
            continue
        if action.isdigit():
            index = int(action)
            if 1 <= index <= len(results):
                show_full_point(results[index - 1][2], query)
            else:
                print("序号超出范围。")


def show_full_point(kp, query=""):
    print()
    line()
    print(f"章节：{kp['chapter'] or '未分章'}")
    print(f"来源：{kp['source_file'] or '未知'}")
    print(f"标记：{'重点' if kp['is_key'] else '普通'}")
    line()
    print(search.highlight(kp["content"], query) if query else kp["content"])
    line()
    pause()


def ask_ai_explain(query, results):
    if not config.ai_ready():
        print("\n未配置 AI 密钥，无法使用 AI 讲解。")
        print("配置方法见【7 AI 增强】或 README 说明。")
        print("不过本地检索已经把原文找出来了，上面的内容就是课件原话。")
        pause()
        return
    materials = [(kp["chapter"] or "未分章", kp["content"]) for _, _, kp in results[:3]]
    print("\n正在把检索到的原文交给模型讲解…")
    text, error = ai_helper.explain(query, materials)
    if error:
        print(error)
    else:
        print()
        line()
        print(text)
        line()
        print("（以上内容由模型依据你的课件原文生成，请注意核对）")
    pause()


# ================================================================ 4 复习重点
def menu_focus():
    book = require_book()
    if not book:
        return

    while True:
        title(f"4. 复习重点　当前教材：[{book['book_code']}] 《{book['book_name']}》")
        print("  1. 按重要程度列出重点（自动打分）")
        print("  2. 查看各章重点分布")
        print("  3. 导出复习提纲 markdown")
        print("  4. 把某条知识点标记为重点")
        print("  0. 返回主菜单")

        choice = ask("\n请选择：")
        if choice is None or choice == "0":
            return
        if choice == "1":
            focus_rank_flow(book)
        elif choice == "2":
            focus_chapter_flow(book)
        elif choice == "3":
            export_outline_flow(book)
        elif choice == "4":
            mark_key_flow(book)
        else:
            print("没有这个选项。")


def focus_rank_flow(book):
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n还没有知识点，请先导入资料。")
        return
    top = ask("列出前几条（回车默认 10）：")
    top_n = int(top) if top.isdigit() else 10

    ranked = search.extract_keys(rows, top_n=top_n)
    print(f"\n按重要程度排序（共 {len(rows)} 条，显示前 {len(ranked)} 条）：\n")
    for index, (score, detail, kp) in enumerate(ranked, start=1):
        mark = "★" if kp["is_key"] else " "
        print(f"{index:>2}. {mark} 重点分 {score}　[{kp['chapter'] or '未分章'}]")
        print(f"    {kp['content'][:100]}{'…' if len(kp['content']) > 100 else ''}")
        if detail:
            print(f"    命中信号词：{'、'.join(detail)}")
        print()
    pause()


def focus_chapter_flow(book):
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n还没有知识点。")
        return
    stat = search.summarize_chapters(rows)
    print("\n各章知识点与重点分布：\n")
    print(f"{'章节':<20}{'知识点':>8}{'重点':>8}{'字数':>8}")
    line()
    for chapter, item in stat.items():
        name = chapter if len(chapter) <= 18 else chapter[:17] + "…"
        print(f"{name:<20}{item['total']:>8}{item['key']:>8}{item['chars']:>8}")
    line()
    print("说明：重点数统计的是手动标记过的条目，其余按内容自动打分。")

    chapter = ask("\n输入章节名查看该章重点（回车跳过）：")
    if chapter:
        ranked = search.extract_keys(rows, chapter=chapter, top_n=5)
        if not ranked:
            print("没有找到这一章，章节名需要和导入时一致。")
        else:
            print()
            for index, (score, detail, kp) in enumerate(ranked, start=1):
                print(f"{index}. 重点分 {score}｜{kp['content'][:80]}…")
    pause()


def export_outline_flow(book):
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n还没有知识点。")
        return

    stat = search.summarize_chapters(rows)
    lines = [
        f"# 《{book['book_name']}》复习提纲",
        "",
        f"- 教材编号：{book['book_code']}",
        f"- 课程：{book['course_name'] or '未填写'}",
        f"- 知识点总数：{len(rows)}",
        "",
        "## 章节概览",
        "",
        "| 章节 | 知识点数 | 标记重点 | 字数 |",
        "| --- | --- | --- | --- |",
    ]
    for chapter, item in stat.items():
        lines.append(f"| {chapter} | {item['total']} | {item['key']} | {item['chars']} |")
    lines.append("")

    for chapter in stat:
        lines.append(f"## {chapter}")
        lines.append("")
        chapter_rows = [row for row in rows if (row["chapter"] or "未分章") == chapter]
        ranked = search.extract_keys(chapter_rows)
        for score, detail, kp in ranked:
            mark = "**[重点]** " if kp["is_key"] or score >= 4 else ""
            lines.append(f"- {mark}{kp['content']}")
            if detail:
                lines.append(f"  - 命中信号：{'、'.join(detail)}")
        lines.append("")

    out_path = BASE_DIR / "data" / f"复习提纲_{book['book_code']}.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n已导出：{out_path}")
    print("这个文件可以直接拖进 Word 或粘贴到笔记软件里当复习清单。")
    pause()


def mark_key_flow(book):
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n还没有知识点。")
        return
    keyword = ask("\n先输入关键词找到那条知识点：")
    if not keyword:
        return
    results = search.search(rows, keyword, top_k=5)
    if not results:
        print("没有找到。")
        return
    for index, (score, _, kp) in enumerate(results, start=1):
        print(f"{index}. [{kp['chapter'] or '未分章'}] "
              f"{'★' if kp['is_key'] else ''}{kp['content'][:60]}…")
    choice = ask("要标记哪一条（序号）：")
    if not choice.isdigit() or not (1 <= int(choice) <= len(results)):
        print("输入有误。")
        return
    kp = results[int(choice) - 1][2]
    db.set_key(kp["id"], 1 - kp["is_key"])
    print(f"已{'取消' if kp['is_key'] else '设为'}重点：{kp['content'][:40]}…")


# ================================================================ 5 习题练习
def menu_quiz():
    book = require_book()
    if not book:
        return

    while True:
        title(f"5. 习题练习　当前教材：[{book['book_code']}] 《{book['book_name']}》")
        print(f"题库共 {db.count_exercises(book['id'])} 道题")
        print("  1. 开始自测")
        print("  2. 录入新习题")
        print("  3. 查看题库")
        print("  4. 错题本")
        print("  5. 用 AI 依据某段原文出题（可选）")
        print("  6. 删除习题")
        print("  0. 返回主菜单")

        choice = ask("\n请选择：")
        if choice is None or choice == "0":
            return
        if choice == "1":
            quiz_flow(book)
        elif choice == "2":
            add_exercise_flow(book)
        elif choice == "3":
            list_exercise_flow(book)
        elif choice == "4":
            wrong_book_flow(book)
        elif choice == "5":
            ai_quiz_flow(book)
        elif choice == "6":
            delete_exercise_flow(book)
        else:
            print("没有这个选项。")


def quiz_flow(book):
    total = db.count_exercises(book["id"])
    if total == 0:
        print("\n题库是空的。可以先用【2 录入新习题】加几道，或者导入演示数据。")
        return

    chapters = db.chapters_of(book["id"])
    print("\n可选章节：")
    print("  0. 全部章节")
    for index, row in enumerate(chapters, start=1):
        count = db.count_exercises(book["id"], row["chapter"])
        print(f"  {index}. {row['chapter']}（{count} 道）")
    pick = ask("选择章节（回车默认全部）：")
    chapter = None
    if pick and pick.isdigit() and 1 <= int(pick) <= len(chapters):
        chapter = chapters[int(pick) - 1]["chapter"]

    size_text = ask(f"本次做几道（回车默认 {config.QUIZ_SIZE}）：")
    size = int(size_text) if size_text.isdigit() and int(size_text) > 0 else config.QUIZ_SIZE
    available = db.count_exercises(book["id"], chapter)
    size = min(size, available)
    if size <= 0:
        print("这个范围里没有题目。")
        return

    questions = db.random_exercises(book["id"], limit=size, chapter=chapter)
    print(f"\n开始自测，共 {len(questions)} 道。简答题输入后自己判分。\n")

    correct = 0
    for index, question in enumerate(questions, start=1):
        line()
        print(f"第 {index}/{len(questions)} 题　[{question['chapter'] or '未分章'}]"
              f"　{question['qtype']}")
        print(question["question"])
        if question["options"]:
            print(f"选项：{question['options']}")

        answer = ask("\n你的答案：")
        if answer is None:
            print("已中断本次练习。")
            return

        qtype = question["qtype"]
        if qtype in ("简答", "论述", "问答"):
            print(f"\n参考答案：{question['answer']}")
            if question["explanation"]:
                print(f"解析：{question['explanation']}")
            is_correct = 1 if confirm("自评：答对了吗？(y/n) ") else 0
        else:
            ok = normalize_answer(answer) == normalize_answer(question["answer"])
            is_correct = 1 if ok else 0
            if ok:
                print("✓ 回答正确")
            else:
                print(f"✗ 回答错误，正确答案：{question['answer']}")
                if question["explanation"]:
                    print(f"解析：{question['explanation']}")

        if is_correct:
            correct += 1
        db.record_attempt(question["id"], answer, is_correct)

    line("═")
    rate = correct / len(questions) * 100
    print(f"本次得分：{correct}/{len(questions)}　正确率 {rate:.0f}%")
    if rate >= 90:
        print("这一章掌握得不错，可以往前推进了。")
    elif rate >= 60:
        print("基本会了，把错题再过一遍。")
    else:
        print("建议回到【3 知识点检索】把相关原文重读一遍，再来一轮。")
    pause()


def add_exercise_flow(book):
    print()
    print("题型可选：选择 / 填空 / 简答")
    qtype = ask("题型（回车默认简答）：") or "简答"
    chapters = [row["chapter"] for row in db.chapters_of(book["id"])]
    if chapters:
        print("已有章节：" + "、".join(chapters))
    chapter = ask("所属章节（可留空）：") or "未分章"
    question = ask("题目：")
    if not question:
        print("题目不能为空。")
        return
    options = ""
    if qtype == "选择":
        options = ask("选项（如 A.xxx B.xxx C.xxx D.xxx）：") or ""
    answer = ask("参考答案：")
    if not answer:
        print("答案不能为空。")
        return
    explanation = ask("解析（可留空）：") or ""

    db.add_exercise(book["id"], question, answer, chapter=chapter,
                    qtype=qtype, options=options, explanation=explanation)
    print("已加入题库。")


def list_exercise_flow(book):
    rows = db.list_exercises(book["id"])
    if not rows:
        print("\n题库是空的。")
        return
    print()
    for index, row in enumerate(rows, start=1):
        print(f"{index}. [{row['chapter'] or '未分章'}] {row['qtype']}　{row['question'][:60]}")
    pause()


def wrong_book_flow(book):
    rows = db.wrong_book(book["id"])
    print()
    if not rows:
        print("错题本是空的，说明最近没做错题，或者还没做过题。")
        pause()
        return
    print(f"最近仍做错的题共 {len(rows)} 道：\n")
    for index, row in enumerate(rows, start=1):
        print(f"{index}. [{row['chapter'] or '未分章'}] {row['question']}")
        print(f"   你的答案：{row['user_answer']}")
        print(f"   正确答案：{row['answer']}")
        if row["explanation"]:
            print(f"   解析：{row['explanation']}")
        print()
    pause()


def ai_quiz_flow(book):
    if not config.ai_ready():
        print("\n未配置 AI 密钥，这个功能暂不可用。")
        print("它只是加分项，不影响本地题库练习。")
        pause()
        return
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n还没有知识点。")
        return
    keyword = ask("围绕哪个知识点出题？（输入关键词）：")
    if not keyword:
        return
    results = search.search(rows, keyword, top_k=1)
    if not results:
        print("没有找到相关原文，AI 出题必须先有课件材料作依据。")
        return
    print("正在出题…")
    text, error = ai_helper.generate_quiz(results[0][2]["content"])
    if error:
        print(error)
        pause()
        return
    print()
    line()
    print(text)
    line()
    if confirm("要把这道题加入题库吗？(y/n) "):
        chapter = results[0][2]["chapter"] or "未分章"
        db.add_exercise(book["id"], f"[AI 生成] {keyword}", text,
                        chapter=chapter, qtype="简答", explanation="由 AI 依据课件原文生成")
        print("已加入题库。")
    pause()


def delete_exercise_flow(book):
    rows = db.list_exercises(book["id"])
    if not rows:
        print("\n题库是空的。")
        return
    for index, row in enumerate(rows, start=1):
        print(f"{index}. [{row['chapter'] or '未分章'}] {row['question'][:60]}")
    choice = ask("删除第几道（回车取消）：")
    if not choice.isdigit() or not (1 <= int(choice) <= len(rows)):
        return
    target = rows[int(choice) - 1]
    if confirm(f"确认删除「{target['question'][:30]}…」？(y/n) "):
        print("已删除。" if db.delete_exercise(target["id"]) else "删除失败。")


# ================================================================ 6 学习统计
def menu_stats():
    book = require_book()
    if not book:
        return

    title(f"6. 学习统计　[{book['book_code']}] 《{book['book_name']}》")
    kp_count = len(db.list_knowledge(book["id"]))
    ex_count = db.count_exercises(book["id"])
    print(f"知识点 {kp_count} 条　习题 {ex_count} 道")

    stats = db.chapter_stats(book["id"])
    if not stats:
        print("\n还没有练习记录。到【5 习题练习】做一轮就有了。")
        pause()
        return

    print("\n各章练习情况：")
    print(f"{'章节':<20}{'作答':>6}{'正确':>6}{'正确率':>10}")
    line()
    weak = []
    for row in stats:
        total = row["total"] or 0
        correct = row["correct"] or 0
        rate = correct / total * 100 if total else 0
        name = (row["chapter"] or "未分章")
        name = name if len(name) <= 18 else name[:17] + "…"
        print(f"{name:<20}{total:>6}{correct:>6}{rate:>9.0f}%")
        if total >= 2 and rate < 60:
            weak.append((name, rate))

    total_all, correct_all = db.total_attempts()
    if total_all:
        print()
        print(f"累计作答 {total_all} 次，总正确率 {correct_all / total_all * 100:.0f}%")

    if weak:
        print("\n薄弱章节（正确率低于 60%）：")
        for name, rate in sorted(weak, key=lambda item: item[1]):
            print(f"  · {name}　{rate:.0f}%")
        print("\n建议：优先复习这些章节，在【4 复习重点】导出提纲看一遍。")
    pause()


# ================================================================ 7 AI 增强
def menu_ai():
    title("7. AI 增强（可选）")
    if config.ai_ready():
        print("状态：已启用")
        print(f"接口：{config.AI_BASE_URL}")
        print(f"模型：{config.AI_MODEL}")
    else:
        print("状态：未启用（不影响本地检索、重点提取、题库练习）")

    print("\n这个模块只做一件事：先用本地检索找到你的课件原文，再让模型基于原文讲解、")
    print("总结或出题。材料之外的内容它不会补充，所以比直接问通用 AI 更贴近你的课件。")

    print("\n  1. 输入一个知识点，基于课件原文生成讲解")
    print("  2. 生成整门课的复习提纲（AI 总结版）")
    print("  3. 查看配置方法")
    print("  0. 返回主菜单")

    choice = ask("\n请选择：")
    if choice is None or choice == "0":
        return

    if choice == "3":
        print("\n在 Windows PowerShell 里设置环境变量（只对当前窗口有效）：")
        print('  $env:REVIEW_AI_KEY   = "你的密钥"')
        print('  $env:REVIEW_AI_URL   = "https://api.deepseek.com/v1"')
        print('  $env:REVIEW_AI_MODEL = "deepseek-chat"')
        print("设置后重新运行 python main.py 即可。")
        print("千万不要把密钥写进代码再推到 GitHub。")
        pause()
        return

    if not config.ai_ready():
        print("\n需要先配置密钥，见上面第 3 项。")
        pause()
        return

    book = require_book()
    if not book:
        return
    rows = db.list_knowledge(book["id"])
    if not rows:
        print("\n还没有知识点。")
        pause()
        return

    if choice == "1":
        keyword = ask("要讲解的知识点：")
        if not keyword:
            return
        results = search.search(rows, keyword, top_k=3)
        if not results:
            print("本地没有检索到相关原文，AI 也不会凭空讲解。")
            pause()
            return
        print("正在生成…")
        text, error = ai_helper.explain(
            keyword, [(kp["chapter"] or "未分章", kp["content"]) for _, _, kp in results]
        )
        print(error if error else f"\n{text}")
        pause()

    elif choice == "2":
        print("正在把整门课的知识点交给模型汇总…（内容多时会慢一些）")
        materials = [(row["chapter"] or "未分章", row["content"]) for row in rows[:40]]
        text, error = ai_helper.summarize(materials)
        if error:
            print(error)
        else:
            print(f"\n{text}")
            if confirm("\n要保存成文件吗？(y/n) "):
                out = BASE_DIR / "data" / f"AI复习提纲_{book['book_code']}.md"
                out.write_text(text, encoding="utf-8")
                print(f"已保存：{out}")
        pause()


# ================================================================ 主程序
def banner():
    print()
    line("═")
    print("   课程复习助手  ·  课件知识库 + 重点提取 + 习题自测")
    book = get_current_book()
    if book:
        print(f"   当前教材：[{book['book_code']}] 《{book['book_name']}》")
    else:
        print("   当前教材：未选择")
    if config.ai_ready():
        print("   AI 增强：已启用")
    else:
        print("   AI 增强：未启用（不影响本地功能）")
    line("═")


def main_menu():
    while True:
        banner()
        print("  1. 教材与课程管理")
        print("  2. 资料导入（课件 / 笔记）")
        print("  3. 知识点检索")
        print("  4. 复习重点")
        print("  5. 习题练习")
        print("  6. 学习统计")
        print("  7. AI 增强（可选）")
        print("  0. 退出")

        choice = ask("\n请选择：")
        if choice is None or choice == "0":
            print("\n再见，祝复习顺利。")
            return
        if choice == "1":
            menu_textbook()
        elif choice == "2":
            menu_import()
        elif choice == "3":
            menu_search()
        elif choice == "4":
            menu_focus()
        elif choice == "5":
            menu_quiz()
        elif choice == "6":
            menu_stats()
        elif choice == "7":
            menu_ai()
        else:
            print("没有这个选项，请输入 0-7。")


def main():
    db.init_db()
    load_state()

    if len(sys.argv) > 1 and sys.argv[1] in ("demo", "--demo"):
        _, message = demo_data.load_demo(force="--force" in sys.argv)
        print(message)

    try:
        main_menu()
    except KeyboardInterrupt:
        print("\n已退出。")


if __name__ == "__main__":
    main()