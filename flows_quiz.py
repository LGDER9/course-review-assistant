# -*- coding: utf-8 -*-
"""
flows_quiz.py —— 习题练习这一摊的命令行流程

从 flows.py 拆出来的：自测、录题、批量导入、错题本、模拟卷、AI 出题、删题。
只用到 console 的问答小工具和 db / grading / paper 这些模块，
不 import flows，所以不会被主菜单反向依赖成环。
"""

from pathlib import Path

import ai_helper
import bulk_import
import cloze
import db
import grading
import linker
import mathcheck
import paper
from app_state import require_book
from console import ask, clean_path, confirm, line, normalize_answer, pause, title
from outline import hint_of as guess_title


def menu_quiz():
    book = require_book()
    if not book:
        return

    while True:
        title(f"6. 习题练习　当前教材：[{book['book_code']}] 《{book['book_name']}》")
        print(f"题库共 {db.count_exercises(book['id'])} 道题")
        print("  1. 开始自测")
        print("  2. 录入新习题")
        print("  3. 查看题库")
        print("  4. 错题本")
        print("  5. 用 AI 依据某段原文出题（可选）")
        print("  6. 生成一套模拟卷")
        print("  7. 删除习题")
        print("  8. 从表格批量导入题库")
        print("  9. 挖空自测（不用题库，直接挖知识点）")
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
            paper_flow(book)
        elif choice == "7":
            delete_exercise_flow(book)
        elif choice == "8":
            bulk_import_flow(book)
        elif choice == "9":
            cloze_flow(book)
        else:
            print("没有这个选项。")


def paper_flow(book):
    """按题型占比出一套模拟卷。"""
    if not paper.types_with_stock(book["id"]):
        print("\n题库是空的，出不了卷子。先录入几道题，或者导入演示数据。")
        return

    chapters = db.exercise_chapters(book["id"])
    chapter = None
    if chapters:
        print("\n出卷范围：")
        print("  0. 全书")
        for index, row in enumerate(chapters, start=1):
            print(f"  {index}. {row['chapter'] or '未分章'}（{row['cnt']} 道）")
        pick = ask("选择（回车默认全书）：")
        if pick and pick.isdigit() and 1 <= int(pick) <= len(chapters):
            chapter = chapters[int(pick) - 1]["chapter"]

    stock = dict(paper.types_with_stock(book["id"], chapter))
    total_stock = sum(stock.values())
    if total_stock == 0:
        print("这个范围里没有题，换个范围试试。")
        return

    print(f"\n可用题型（共 {total_stock} 道）：")
    for name, count in stock.items():
        print(f"  {name}　{count} 道")

    default_total = min(10, total_stock)
    text = ask(f"\n这套卷子出几道题（回车默认 {default_total}）：")
    total = int(text) if text.isdigit() and int(text) > 0 else default_total

    print("\n填各题型占的百分比，不出的填空格或 0。")
    ratios = {}
    for name, count in stock.items():
        value_text = ask(f"  {name}（题库 {count} 道）占 %：")
        value = float(value_text) if value_text and re.fullmatch(r"\d+(\.\d+)?", value_text) else 0.0
        ratios[name] = value
    if not any(ratios.values()):
        print("占比都没填，就按各题型平均分配。")
        ratios = {name: 1.0 for name in stock}

    counts, notes = paper.allocate(ratios, total, dict(stock))
    plan = "、".join(f"{name} {count} 道" for name, count in counts.items() if count)
    if not plan:
        print("按这个设置出不了题，检查一下占比。")
        return
    print(f"\n计划出 {sum(counts.values())} 题：{plan}")
    for note in notes:
        print(f"※ {note}")
    if ask("\n就这样出？（回车确认，输入 n 重来）：") in ("n", "N", "no"):
        return

    result = paper.generate(book["id"], total, ratios, chapter=chapter)
    if result["total"] == 0:
        print("一道题也没抽到，可能是题库刚被清空了。")
        return

    print("\n" + "=" * 60)
    print(paper.to_text(result, book["book_code"], book["book_name"], chapter=chapter))
    print("=" * 60)

    save = ask("\n保存成 Markdown 好打印？（回车保存，输入 n 不保存）：")
    if save not in ("n", "N", "no"):
        minutes = max(30, result["total"] * 6)
        out_path = BASE_DIR / "data" / paper.default_filename(book["book_code"])
        saved, images = paper.export_paper(
            out_path, result, book["book_code"], book["book_name"],
            chapter=chapter, minutes=minutes)
        print(f"已保存：{saved}")
        if images:
            print(f"　 {images} 张题图放在：{saved.parent / (saved.stem + '_图片')}")
    pause()


def push_back_hint(book, question):
    """
    答错之后：在课件里找出这道题考的那段原文，放回明天的复习队列。
    找不到就安静地跳过，不打断做题节奏。
    """
    found = linker.push_question_back(book["id"], question)
    if not found:
        return
    names = "、".join(guess_title(kp["content"]) for _score, kp in found)
    print(f"↺ 已把相关原文「{names}」放回明天的复习队列，明天再见到它。")


def quiz_flow(book):
    total = db.count_exercises(book["id"])
    if total == 0:
        print("\n题库是空的。可以在【6 习题练习】里录入几道，或者导入演示数据。")
        return

    chapters = db.exercise_chapters(book["id"])
    print("\n可选章节（只列有题的章节）：")
    print("  0. 全部章节")
    for index, row in enumerate(chapters, start=1):
        print(f"  {index}. {row['chapter'] or '未分章'}（{row['cnt']} 道）")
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
    print(f"\n开始自测，共 {len(questions)} 道。"
          "简答题会先给一个「关键词覆盖度」参考分，你还可以改判。\n")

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
        if qtype == "计算":
            print(f"\n参考答案：{question['answer']}")
            if question["explanation"]:
                print(f"解析：{question['explanation']}")
            result = mathcheck.compare(question["answer"], answer)
            print()
            print(mathcheck.describe(result))
            choice = ask(f"\n按算出来的结果判为「{'对' if result['ok'] else '错'}」：直接回车采纳，"
                         "输入 y 判对 / n 判错：")
            if choice is not None and choice.lower() in ("y", "是", "1"):
                is_correct = 1
            elif choice is not None and choice.lower() in ("n", "否", "0"):
                is_correct = 0
            else:
                is_correct = 1 if result["ok"] else 0
        elif qtype in ("简答", "论述", "问答"):
            print(f"\n参考答案：{question['answer']}")
            if question["explanation"]:
                print(f"解析：{question['explanation']}")
            result = grading.grade(answer, question["answer"])
            print()
            print(grading.describe(result))
            choice = ask(f"\n按参考判为「{result['verdict']}」：直接回车采纳，"
                         "输入 y 判对 / n 判错：")
            if choice is not None and choice.lower() in ("y", "是", "1"):
                is_correct = 1
            elif choice is not None and choice.lower() in ("n", "否", "0"):
                is_correct = 0
            else:
                is_correct = result["correct"]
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
        if not is_correct:
            push_back_hint(book, question)

    line("═")
    rate = correct / len(questions) * 100
    print(f"本次得分：{correct}/{len(questions)}　正确率 {rate:.0f}%")
    if rate >= 90:
        print("这一章掌握得不错，可以往前推进了。")
    elif rate >= 60:
        print("基本会了，把错题再过一遍。")
    else:
        print("建议回到【4 知识点检索】把相关原文重读一遍，再来一轮。")
    pause()


def add_exercise_flow(book):
    print()
    print("题型可选：选择 / 填空 / 判断 / 简答 / 计算")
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


def cloze_flow(book):
    """挖空自测：从知识点正文里挑术语挖掉，让人默写。不写题库，也不动正确率。"""
    chapters = [row["chapter"] for row in db.chapters_of(book["id"])]
    if not chapters:
        print("\n这本书还没有知识点，先到菜单 3 导课件。")
        pause()
        return

    print("\n章节：" + "、".join(name or "未分章" for name in chapters))
    pick = ask("只练某一章？直接回车练全部：")
    chapter = pick if pick and pick in chapters else None

    try:
        size = int(ask("练几题（回车默认 5）：") or 5)
    except ValueError:
        size = 5

    items = cloze.build(book["id"], chapter, limit=max(1, min(size, 50)))
    if not items:
        print("这一章没有能挖空的句子，换一章或先补课件。")
        pause()
        return

    right = 0
    for index, item in enumerate(items, start=1):
        print()
        line("─")
        print(f"第 {index} / {len(items)} 题　[{item['chapter'] or '未分章'}]")
        print(item["question"])
        typed = ask("横线上是什么：")
        if typed is None:
            break
        ok = cloze.check(typed, item["answer"])
        right += 1 if ok else 0
        if ok:
            print("✓ 对")
        else:
            where = f"（原文第 {item['page']} 页）" if item.get("page") else ""
            print(f"✗ 答案是「{item['answer']}」{where}")

    print(f"\n这一轮命中 {right} / {len(items)}。挖空不计入题库正确率。")
    pause()


def bulk_import_flow(book):
    """一次导入一批题：CSV，或者从 Excel 直接复制出来的制表符文本。"""
    print()
    print("表头：章节,题型,题干,选项,答案,解析　（后四列可留空，顺序须一致）")
    print("题型写：选择 / 填空 / 判断 / 简答 / 论述 / 问答 / 计算")
    raw = ask("文件路径（CSV 或 txt）：")
    if not raw:
        return
    path = Path(clean_path(raw))
    if not path.exists():
        print(f"找不到文件：{path}")
        return

    items, errors = bulk_import.parse_file(path)
    for item in items:
        db.add_exercise(book["id"], item["question"], item["answer"],
                        chapter=item["chapter"], qtype=item["qtype"],
                        options=item["options"], explanation=item["explanation"])
    print(f"\n导入完成：新增 {len(items)} 道题。")
    if errors:
        print(f"有 {len(errors)} 行被跳过（前 8 行）：")
        for line_no, reason in errors[:8]:
            print(f"  第 {line_no} 行：{reason}")
    pause()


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
    print(f"还没攻克的题共 {len(rows)} 道（连续答对两次才移出）：\n")
    for index, row in enumerate(rows, start=1):
        print(f"{index}. [{row['chapter'] or '未分章'}] {row['question']}")
        print(f"   你的答案：{row['user_answer']}")
        print(f"   正确答案：{row['answer']}")
        print("   状态：" + ("上次答对，再对一次就移出" if row["last_ok"] else "上次答错"))
        if row["explanation"]:
            print(f"   解析：{row['explanation']}")
        print()

    pick = ask("输入 a 把这些错题对应的原文全部加入复习队列，直接回车返回：")
    if pick and pick.lower() == "a":
        count = 0
        for row in rows:
            count += len(linker.push_question_back(book["id"], row))
        if count:
            print(f"已加入 {count} 条原文，明天复习时会自动出现。")
        else:
            print("这些题都没能在课件里找到对应原文，可能是题库和课件不是同一门课。")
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


# ================================================================ 7 学习统计
