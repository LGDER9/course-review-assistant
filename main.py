# -*- coding: utf-8 -*-
"""
main.py —— 程序入口

运行方式：
    python main.py           进入交互菜单
    python main.py demo      直接导入内置演示数据后进入菜单

具体每个菜单做什么在 flows.py，这里只保留横幅、菜单分发和启动。
"""

import sys

import app_state
import config
import db
import demo_data
import outline
from app_state import get_current_book, load_state
from console import ask, line
from flows import (
    menu_ai, menu_focus, menu_import, menu_quiz, menu_review,
    menu_search, menu_stats, menu_textbook, menu_data,
)


# ================================================================ 卡片提示词
def guess_title(content):
    """从正文里猜一个提示词，当卡片的正面。实现放在 outline.py，图形界面和导出也用它。"""
    return outline.hint_of(content)


# ================================================================ 主程序
def banner():
    print()
    line("═")
    print("   课程复习助手  ·  间隔重复复习 + 课件知识库 + 习题自测")
    book = get_current_book()
    if book:
        print(f"   当前教材：[{book['book_code']}] 《{book['book_name']}》")
        due = db.count_due(book["id"])
        done = db.reviewed_today(book["id"])
        if due:
            print(f"   今日待复习 {due} 条　已复习 {done} 条")
        else:
            print(f"   今日没有待复习的内容　已复习 {done} 条")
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
        print("  1. 今日复习")
        print("  2. 教材与课程管理")
        print("  3. 资料导入（课件 / 笔记）")
        print("  4. 知识点检索")
        print("  5. 复习重点")
        print("  6. 习题练习")
        print("  7. 学习统计")
        print("  8. AI 增强（可选）")
        print("  9. 数据维护（备份 / 恢复 / 导出）")
        print("  0. 退出")

        choice = ask("\n请选择：")
        if choice is None or choice == "0":
            print("\n再见，祝复习顺利。")
            return
        if choice == "1":
            menu_review()
        elif choice == "2":
            menu_textbook()
        elif choice == "3":
            menu_import()
        elif choice == "4":
            menu_search()
        elif choice == "5":
            menu_focus()
        elif choice == "6":
            menu_quiz()
        elif choice == "7":
            menu_stats()
        elif choice == "8":
            menu_ai()
        elif choice == "9":
            menu_data()
        else:
            print("没有这个选项，请输入 0-9。")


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
