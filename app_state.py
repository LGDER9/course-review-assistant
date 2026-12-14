# -*- coding: utf-8 -*-
"""
app_state.py —— 当前教材与每日目标

两个小状态：当前教材编号、每日复习目标，存在 data/state.json 里，下次打开还在同一本书、同一个目标上。
单独成模块是因为 flows.py 和 main.py 都要用它，放在任一边都会变成循环引用。
"""

import json
from pathlib import Path

import db
import demo_data
from console import ask, confirm

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "data" / "state.json"

current_book_code = None
daily_goal = None
theme = None
window = None

DAILY_GOAL_MIN = 1
DAILY_GOAL_MAX = 200


# ================================================================ 状态（当前教材）
def load_state():
    global current_book_code, daily_goal, theme, window
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        current_book_code = data.get("book_code")
        daily_goal = data.get("daily_goal")
        theme = data.get("theme")
        window = data.get("window")
    except Exception:
        current_book_code = None
        daily_goal = None
        theme = None
        window = None


def save_state():
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(
        json.dumps({"book_code": current_book_code, "daily_goal": daily_goal,
                    "theme": theme, "window": window}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def clamp_goal(value):
    """把界面/配置文件里的目标收进 1..200；不是整数就返回 None，交给调用方兜底。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return max(DAILY_GOAL_MIN, min(DAILY_GOAL_MAX, number))


def get_daily_goal():
    """没设过就用 config 里的默认值，设过就用存下来的。"""
    if daily_goal:
        return clamp_goal(daily_goal)
    import config
    return clamp_goal(getattr(config, "DAILY_GOAL", 20)) or 20


def set_daily_goal(value):
    """改目标并立刻落盘；非法值不写入，返回当前生效值。"""
    global daily_goal
    number = clamp_goal(value)
    if number is None:
        return get_daily_goal()
    daily_goal = number
    save_state()
    return number


def get_window():
    """上次关窗时的位置和大小，形如 1180x800+120+80；没记录过就返回空。"""
    return window


def set_window(geometry):
    global window
    if not geometry:
        return
    window = str(geometry)
    save_state()


def get_theme():
    """没选过就用默认主题；名字不认识也退回默认，不要让配色把程序卡住。"""
    import ui_widgets
    if theme in ui_widgets.PALETTES:
        return theme
    return ui_widgets.DEFAULT_PALETTE


def set_theme(name):
    global theme
    import ui_widgets
    theme = name if name in ui_widgets.PALETTES else ui_widgets.DEFAULT_PALETTE
    save_state()
    return theme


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
        print("那就先到【2 教材管理】里新增一本教材吧。")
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
