# -*- coding: utf-8 -*-
"""
export.py —— 备份、恢复、导出成 Anki 卡片

三个用途：
    备份     整库导成一个 JSON，换电脑、交作业前存一份，不怕误删
    恢复     从 JSON 读回来，编号冲突时自动加「-副本」，不会覆盖现有数据
    Anki     导成制表符分隔的 txt，Anki「导入」直接认，手机上也能背

为什么不直接导出 .apkg：
    .apkg 是压缩包加 SQLite，自己拼容易出错，而且需要额外依赖。
    Anki 原生支持「文本导入」，导 TSV 反而更稳，老师也看得懂文件内容。
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import db
import outline
import questions

DATA_DIR = Path(__file__).resolve().parent / "data"

FORMAT_VERSION = 1


def _ensure_dir(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def default_backup_name():
    return f"复习助手备份_{datetime.now().strftime('%Y%m%d_%H%M')}.json"


def default_anki_name(book_code):
    return f"Anki卡片_{book_code}.txt"


def backup_payload():
    """整库快照 + 一点元信息，方便以后升级格式时判断版本。"""
    data = db.snapshot()
    counts = {name: len(rows) for name, rows in data.items()}
    payload = {
        "format": FORMAT_VERSION,
        "app": "课程复习助手",
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "counts": counts,
        "data": data,
    }
    return payload


def write_backup(path=None):
    """导出整库到 JSON。返回 (文件路径, 各表条数)。"""
    path = Path(path) if path else DATA_DIR / default_backup_name()
    _ensure_dir(path)
    payload = backup_payload()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path, payload["counts"]


def read_backup(path):
    """读备份文件，顺手把最基本的格式检查做了。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "data" not in data or "textbook" not in data.get("data", {}):
        raise ValueError("这个文件不像是本程序导出的备份（缺少 data.textbook）")
    return data


def _free_code(base):
    """编号被占用了就加 -副本2、-副本3，直到不冲突。"""
    if not db.get_textbook(base):
        return base
    index = 2
    while db.get_textbook(f"{base}-副本{index}"):
        index += 1
    return f"{base}-副本{index}"


def restore(path):
    """
    从备份恢复。默认恢复成副本——原来那本书还在，复习进度不会被顶掉。
    返回 [(新编号, 书名, 知识点数, 习题数), ...]。
    """
    payload = read_backup(path)
    data = payload["data"]
    books = data.get("textbook", [])
    knowledge = data.get("knowledge_point", [])
    exercises = data.get("exercise", [])
    attempts = data.get("attempt", [])
    reviews = data.get("review", [])

    restored = []
    for book in books:
        code = _free_code(book["book_code"])
        own_kp = [item for item in knowledge if item.get("textbook_id") == book["id"]]
        own_ex = [item for item in exercises if item.get("textbook_id") == book["id"]]
        kp_ids = {item["id"] for item in own_kp}
        ex_ids = {item["id"] for item in own_ex}
        own_attempts = [item for item in attempts if item.get("exercise_id") in ex_ids]
        own_reviews = [item for item in reviews if item.get("kp_id") in kp_ids]
        result = db.restore_book(book, own_kp, own_ex, own_attempts, own_reviews, book_code=code)
        if result:
            restored.append((result[0], book.get("book_name", ""), result[1], result[2]))
    return restored


def anki_text(textbook_id, chapter=None):
    """
    导成 Anki 能直接吃的文本：正面是术语提示，背面是原文加出处，标签带章节和重点。
    开头三行 #separator/#html/#tags 是 Anki 的导入声明，缺了就会把制表符当普通字符。
    """
    rows = db.list_knowledge(textbook_id, chapter)
    if not rows:
        return "", 0

    def one_line(text):
        return " ".join((text or "").split())

    lines = ["#separator:tab", "#html:true", "#deck:课程复习"]
    for row in rows:
        # 正面是问句，导到 Anki 手机上也是"问我一下"，不是一个孤零零的词
        front = questions.question_of(row["content"])
        back = one_line(row["content"])
        if row["page_no"]:
            back += f"<br><i>第 {row['page_no']} 页</i>"
        tags = []
        if row["chapter"]:
            tags.append(one_line(row["chapter"]).replace(" ", "_"))
        tags.append("重点" if row["is_key"] else "知识点")
        # 制表符和换行会破坏行结构，先压掉
        lines.append(f"{one_line(front)}\t{back}\t{' '.join(tags)}")
    return "\n".join(lines) + "\n", len(rows)


def write_anki(path, textbook_id, chapter=None):
    """导出 Anki 卡片到文件，返回 (路径, 卡片数)。"""
    content, count = anki_text(textbook_id, chapter)
    if not content:
        return None, 0
    path = Path(path)
    _ensure_dir(path)
    path.write_text(content, encoding="utf-8")
    return path, count


if __name__ == "__main__":
    db.init_db()
    try:
        path, counts = write_backup()
        print(f"已备份到：{path}")
        print("各表条数：" + "　".join(f"{name} {count}" for name, count in counts.items()))
    except sqlite3.Error as exc:
        print(f"备份失败：{exc}")