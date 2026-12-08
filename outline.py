# -*- coding: utf-8 -*-
"""
outline.py —— 复习提纲

按章节把知识点排成一份能打印的提纲：先给一张章节概览表，
再逐章列出内容，自动重点（命中"定义 / 结论 / 复杂度"这类信号词）和手动标记的重点都打上标记。

命令行版和图形版都调这里，保证两边导出的文件一模一样。
"""

import re

import db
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
    从正文里猜一个提示词，当卡片的正面。
    大多数知识点是「术语 + 是/指/：+ 解释」的结构，取术语那一截当提示刚好，
    既能提示考的是哪个概念，又不至于把答案抖出来。猜不出来就截前 14 个字。
    命令行、图形界面、Anki 导出都调这一个，免得三处逻辑各自跑偏。
    """
    text = (content or "").strip()
    # 注意不要用「指」当分隔符，"指针" 会把词切断；单个字的术语（如「栈」）反而是最好的提示
    match = re.match(r"^(.{1,16}?)(是|：|:|，|,|。|通过|利用|采用)", text)
    if match and match.group(1).strip():
        hint = match.group(1).strip()
        # 「栈的典型应用有：」这种，切完会留个「有」字，读着别扭，去掉
        for tail in ("有", "为", "包括", "如下", "即", "则", "是指"):
            if len(hint) > len(tail) + 1 and hint.endswith(tail):
                hint = hint[:-len(tail)]
                break
        return hint
    return text[:14]