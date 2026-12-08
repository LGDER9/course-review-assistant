# -*- coding: utf-8 -*-
"""
srs.py —— 间隔重复调度算法（SM-2）

为什么选 SM-2：
    SuperMemo 在 1980 年代提出，Anki 早期版本也用这套。它参数少、能手算、
    逻辑只有几行，答辩时能完整讲清楚，比塞一个黑盒模型靠谱。

每个知识点只维护三个数字：
    ease     难度因子，初始 2.5，越高说明这条越容易记，间隔长得越快
    interval 当前间隔（天）
    reps     连续答对的次数

三档反馈（对应键盘 1 / 2 / 3）：
    1 忘了   quality=2   判定为失败，间隔重置为 1 天，reps 归零，ease 下调
    2 模糊   quality=3   算通过，间隔按 ease 增长
    3 记得   quality=5   算通过，ease 上调，间隔增长更快

间隔规则：
    第 1 次通过 → 1 天
    第 2 次通过 → 6 天
    之后每次    → 上次间隔 × ease（四舍五入）
    所以连续答对会得到 1、6、16、45、126…… 这样的间隔，
    答不上来的内容会立刻回到明天再见，正好对应「忘得越快、见得越勤」。
"""

from datetime import date, timedelta

MIN_EASE = 1.3      # 难度因子的下限，再低会退化成每两天复习一次
MAX_EASE = 2.8      # 上限，避免过度自信

# 界面上的三档反馈映射到 SM-2 的 quality 分
QUALITY = {1: 2, 2: 3, 3: 5}


def next_schedule(ease, interval, reps, quality):
    """
    根据本次作答质量，算出下一次的调度。
    返回 (新 ease, 新间隔, 新连续次数, 下次复习日期字符串)。
    """
    ease = float(ease or 2.5)
    interval = int(interval or 0)
    reps = int(reps or 0)

    if quality < 3:
        # 没答上来：从头开始，明天再见到它
        reps = 0
        interval = 1
    else:
        if reps == 0:
            interval = 1
        elif reps == 1:
            interval = 6
        else:
            interval = max(1, round(interval * ease))
        reps += 1

    # 更新难度因子。这个公式来自 SM-2 原文：
    #   EF' = EF + (0.1 - (5-q) * (0.08 + (5-q) * 0.02))
    ease = ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    ease = min(MAX_EASE, max(MIN_EASE, ease))

    due = date.today() + timedelta(days=interval)
    return round(ease, 2), interval, reps, due.strftime("%Y-%m-%d")


def apply(kp, grade):
    """
    传入一条知识点记录和 1/2/3 档反馈，返回调度结果。
    grade 用界面上的 1 忘了 / 2 模糊 / 3 记得。
    """
    quality = QUALITY.get(int(grade), 5)
    return next_schedule(kp["ease"], kp["interval_days"], kp["reps"], quality)


def describe(interval):
    """把天数说成人话，用在界面提示上。"""
    interval = int(interval or 0)
    if interval <= 1:
        return "明天"
    if interval < 7:
        return f"{interval} 天后"
    if interval < 30:
        return f"约 {round(interval / 7)} 周后"
    if interval < 365:
        return f"约 {round(interval / 30)} 个月后"
    return f"约 {interval / 365:.1f} 年后"


def is_mastered(kp):
    """间隔超过 21 天，基本算记住了。用于统计已掌握比例。"""
    return int(kp["interval_days"] or 0) >= 21