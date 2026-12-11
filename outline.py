# -*- coding: utf-8 -*-
"""
outline.py —— 复习提纲

按章节把知识点排成一份能打印的提纲：先给一张章节概览表，
再逐章列出内容，自动重点（命中"定义 / 结论 / 复杂度"这类信号词）和手动标记的重点都打上标记。

命令行版和图形版都调这里，保证两边导出的文件一模一样。
"""

import db
import questions
import search


def chapter_table(book_id):
    """返回 (全部知识点, 各章统计)。统计里每章有 total / key / chars。"""
    rows = db.list_knowledge(book_id)
    return rows, search.summarize_chapters(rows)


def build_markdown(book):
    """生成整份提纲的 Markdown。没有知识点时返回空字符串。"""
    rows, stat = chapter_table(book["id"])
    if not rows:
        return "", stat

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
        for score, detail, kp in search.extract_keys(chapter_rows):
            mark = "**[重点]** " if kp["is_key"] or score >= 4 else ""
            page = f"　〔{kp['source_file']} 第 {kp['page_no']} 页〕" if kp["page_no"] else ""
            lines.append(f"- {mark}{kp['content']}{page}")
            if detail:
                lines.append(f"  - 命中信号：{'、'.join(detail)}")
        lines.append("")

    return "\n".join(lines), stat


def chapter_points(book_id, chapter):
    """某一章按重点分排序的知识点，给界面右侧那块用。"""
    rows = db.list_knowledge(book_id, None if chapter in ("", "全部章节") else chapter)
    return search.extract_keys(rows)


def hint_of(content):
    """
    一个知识点的短名词（「顺序表」「栈」）。
    以前这里自己截句子，现在统一交给 questions 的术语抽取，
    免得卡片正面、导出文件、命令行三处各截各的。
    要卡片正面的问句请用 questions.question_of。
    """
    return questions.topic_of(content)