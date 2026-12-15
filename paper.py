# -*- coding: utf-8 -*-
"""
paper.py —— 模拟卷生成

输入：总题数 + 各题型占比（比如 填空 30%、简答 70%）
输出：一套题、每题分值、参考答案页，可以导出成 Markdown 打印出来做。

两个设计取舍：
1. 占比指的是**题量占比**：填空占 30%、总题数 10，就是 3 道填空 + 7 道简答。
   分值按题数平均分（每题 100 / 总题数），所以满分正好 100，不用纠结怎么分摊。
2. 题数分配用最大余数法，保证加起来正好等于总题数；
   某个题型题库不够时，多出来的名额让给别的题型，并明确告诉你实情，
   而不是悄悄少出几道题。
"""

import random
import shutil
from datetime import datetime
from pathlib import Path

import db


# 卷面顺序：越靠前的题型越常出现在试卷开头
ORDER = ["选择", "单选", "多选", "判断", "填空", "名词解释", "简答", "论述", "计算", "分析", "问答"]


def order_key(qtype):
    """让卷面上的题型按常见顺序排，而不是按题库里的数量排。"""
    name = (qtype or "").replace("题", "")
    return ORDER.index(name) if name in ORDER else len(ORDER)


def types_with_stock(book_id, chapter=None):
    """这本书（可限定章节）有哪些题型、各多少道。按卷面顺序排。"""
    rows = db.list_exercises(book_id, chapter)
    counter = {}
    for row in rows:
        counter[row["qtype"]] = counter.get(row["qtype"], 0) + 1
    return sorted(counter.items(), key=lambda item: (order_key(item[0]), -item[1], item[0]))


def allocate(ratios, total, stock):
    """
    按占比把总题数分给各题型。
    ratios: {题型: 占比数字}，只处理占比 > 0 的
    stock:  {题型: 题库里有几道}
    返回 ({题型: 题数}, [提示信息])
    """
    result = {qtype: 0 for qtype in ratios}
    usable = [(qtype, ratio) for qtype, ratio in ratios.items()
              if ratio > 0 and stock.get(qtype, 0) > 0]
    notes = []

    if not usable or total <= 0:
        return result, ["没有可用的题目，先检查题型占比和题库。"]

    weight = sum(ratio for _qtype, ratio in usable)
    ideal = {qtype: total * ratio / weight for qtype, ratio in usable}

    for qtype, _ratio in usable:
        result[qtype] = min(int(ideal[qtype]), stock[qtype])

    capacity = sum(stock[qtype] for qtype, _ratio in usable)
    target = min(total, capacity)

    # 最大余数法：先按整数部分分，剩下的名额按小数部分从大到小补
    while sum(result.values()) < target:
        candidates = [(ideal[qtype] - int(ideal[qtype]), qtype)
                      for qtype, _ratio in usable if result[qtype] < stock[qtype]]
        if not candidates:
            break
        candidates.sort(reverse=True)
        result[candidates[0][1]] += 1

    if target < total:
        notes.append(f"题库里这些题型一共只有 {capacity} 道，出不满 {total} 道，"
                     f"实际出了 {target} 道。")

    # 有题型被库存卡住时，提醒一句，免得以为程序算错了
    for qtype, _ratio in usable:
        if int(ideal[qtype]) > stock[qtype]:
            notes.append(f"{qtype}按占比该出 {int(ideal[qtype])} 道，"
                         f"但题库里只有 {stock[qtype]} 道，已经尽量补到别的题型。")

    return result, notes


def score_plan(total):
    """
    每题分值：把 100 分平均分给所有题，除不尽的零头放到最后一题。
    返回 (每题分值, 末题分值, 满分)。
    真实考卷也是这么处理的，卷面上的乘法能对上，不会出现满分 99.4 这种数。
    """
    if total <= 0:
        return 0, 0, 0
    per = round(100 / total, 1)
    last = round(100 - per * (total - 1), 1)
    return per, last, 100


def generate(book_id, total, ratios, chapter=None, seed=None):
    """
    生成一套卷子。
    返回 dict：sections 里每项是 (题型, [习题记录...])，还有每题分值、提示和总题数。
    """
    rows = db.list_exercises(book_id, chapter)
    by_type = {}
    for row in rows:
        by_type.setdefault(row["qtype"], []).append(row)

    stock = {qtype: len(items) for qtype, items in by_type.items()}
    counts, notes = allocate(ratios, total, stock)

    rng = random.Random(seed)
    sections = []
    for qtype, count in sorted(counts.items(), key=lambda item: (order_key(item[0]), item[0])):
        if count <= 0:
            continue
        sections.append((qtype, rng.sample(by_type[qtype], count)))

    actual = sum(len(picks) for _qtype, picks in sections)
    per_score, last_score, full_score = score_plan(actual)

    return {
        "sections": sections,
        "notes": notes,
        "total": actual,
        "per_score": per_score,
        "last_score": last_score,
        "full_score": full_score,
    }


def title_of(exercise):
    """题型小标题，比如「一、填空题」。"""
    return exercise + ("" if exercise.endswith("题") else "题")


def to_markdown(paper, book_code, book_name, chapter=None, minutes=None,
                image_links=None):
    """把卷子渲染成 Markdown，题卷和答案分两页，方便直接打印。"""
    today = datetime.now().strftime("%Y-%m-%d")
    lines = []
    lines.append(f"# 模拟卷 · {book_name}")
    lines.append("")
    lines.append(f"- 教材编号：{book_code}")
    if chapter:
        lines.append(f"- 范围：{chapter}")
    lines.append(f"- 生成日期：{today}")
    lines.append(f"- 题量：{paper['total']} 题　满分：{paper['full_score']} 分")
    if paper["total"] and paper["per_score"] != paper["last_score"]:
        lines.append(f"- 计分：每题 {paper['per_score']} 分，最后一题 {paper['last_score']} 分")
    else:
        lines.append(f"- 计分：每题 {paper['per_score']} 分")
    if minutes:
        lines.append(f"- 建议用时：{minutes} 分钟")
    lines.append("")

    if paper["notes"]:
        lines.append("> 出卷提示：" + "；".join(paper["notes"]))
        lines.append("")

    number = 1
    numerals = "一二三四五六七八九十"
    for index, (qtype, picks) in enumerate(paper["sections"]):
        mark = numerals[index] if index < len(numerals) else str(index + 1)
        lines.append(f"## {mark}、{title_of(qtype)}（共 {len(picks)} 题，每题 {paper['per_score']} 分）")
        lines.append("")
        for exercise in picks:
            lines.append(f"**{number}.** {exercise['question']}")
            if image_links and exercise["image"] in image_links:
                lines.append("")
                lines.append(f"![配图]({image_links[exercise['image']]})")
            if exercise["options"]:
                lines.append("")
                for option in exercise["options"].replace("；", "\n").splitlines():
                    if option.strip():
                        lines.append(f"　　{option.strip()}")
            lines.append("")
            number += 1

    lines.append("---")
    lines.append("")
    lines.append("## 参考答案与解析")
    lines.append("")
    number = 1
    for qtype, picks in paper["sections"]:
        lines.append(f"### {title_of(qtype)}")
        lines.append("")
        for exercise in picks:
            lines.append(f"**{number}.** {exercise['answer']}")
            if exercise["explanation"]:
                lines.append(f"　解析：{exercise['explanation']}")
            lines.append("")
            number += 1

    return "\n".join(lines)


def to_text(paper, book_code, book_name, chapter=None, image_links=None):
    """命令行版用的纯文本卷子，不带 Markdown 符号。"""
    lines = [f"模拟卷 · {book_name}（{book_code}）"]
    if chapter:
        lines.append(f"范围：{chapter}")
    if paper["total"]:
        score = f"每题 {paper['per_score']} 分"
        if paper["per_score"] != paper["last_score"]:
            score += f"，最后一题 {paper['last_score']} 分"
        lines.append(f"共 {paper['total']} 题　{score}　满分 {paper['full_score']} 分")
    for note in paper["notes"]:
        lines.append(f"※ {note}")
    lines.append("")

    number = 1
    numerals = "一二三四五六七八九十"
    for index, (qtype, picks) in enumerate(paper["sections"]):
        mark = numerals[index] if index < len(numerals) else str(index + 1)
        lines.append(f"{mark}、{title_of(qtype)}（共 {len(picks)} 题）")
        for exercise in picks:
            lines.append(f"  {number}. {exercise['question']}")
            if image_links and exercise["image"] in image_links:
                lines.append(f"     [配图：{image_links[exercise['image']]}]")
            if exercise["options"]:
                lines.append(f"     选项：{exercise['options']}")
            number += 1
        lines.append("")

    lines.append("—— 参考答案 ——")
    number = 1
    for _qtype, picks in paper["sections"]:
        for exercise in picks:
            line = f"  {number}. {exercise['answer']}"
            if exercise["explanation"]:
                line += f"　（{exercise['explanation']}）"
            lines.append(line)
            number += 1
    return "\n".join(lines)


def score_list(data):
    """每道题各值多少分：前面每题一样，零头都压在最后一题，加起来正好 100。"""
    total = data.get("total", 0)
    if total <= 0:
        return []
    return [data["per_score"]] * (total - 1) + [data["last_score"]]


def default_filename(book_code):
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return f"模拟卷_{book_code}_{stamp}.md"

def copy_images(data, target_dir, folder="图片"):
    """
    把卷子里用到的题图拷到 target_dir/folder 下，返回 ({题库里的相对路径: 卷子里的相对链接}, 张数)。

    改名成 01_xxx.png：不同课件的整页图都叫 page_3.png，同名会互相盖掉。
    Markdown 里用相对链接，把 .md 和图片文件夹一起打包发给同学也能看图。
    """
    target = Path(target_dir) / folder
    links = {}
    index = 0
    for _qtype, picks in data["sections"]:
        for exercise in picks:
            rel = (exercise["image"] or "").strip()
            if not rel or rel in links:
                continue
            source = Path(db.DB_PATH).parent / rel
            if not source.exists():
                continue
            target.mkdir(parents=True, exist_ok=True)
            index += 1
            name = f"{index:02d}_{source.name}"
            shutil.copy2(source, target / name)
            links[rel] = f"{folder}/{name}"
    return links, len(links)


def export_paper(path, data, book_code, book_name, chapter=None, minutes=None):
    """
    存成 .md 或 .txt。卷子里有题图就顺手拷一份到旁边的「<文件名>_图片」文件夹，
    Markdown 里插 ![](图片/01_page_3.png)，纯文本里写 [配图：…]。
    返回 (路径, 拷了几张图)。
    """
    path = Path(path)
    links, count = copy_images(data, path.parent, folder=f"{path.stem}_图片")
    if path.suffix.lower() == ".txt":
        content = to_text(data, book_code, book_name, chapter=chapter,
                          image_links=links or None)
    else:
        content = to_markdown(data, book_code, book_name, chapter=chapter,
                              minutes=minutes, image_links=links or None)
    path.write_text(content, encoding="utf-8")
    return path, count
