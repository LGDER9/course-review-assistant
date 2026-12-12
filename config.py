# -*- coding: utf-8 -*-
"""
config.py —— 配置

AI 功能是可选的：不填密钥，整个项目依然可以正常使用（本地检索 + 题库练习）。
推荐用环境变量配置，不要把自己的密钥写进代码再推到 GitHub。

Windows PowerShell 设置方式（当前窗口生效）：
    $env:REVIEW_AI_KEY  = "你的密钥"
    $env:REVIEW_AI_URL  = "https://api.openai.com/v1"
    $env:REVIEW_AI_MODEL = "gpt-4o-mini"
"""

import os

# 是否启用 AI 增强：留空则自动判断（有密钥就开启）
AI_ENABLED = os.getenv("REVIEW_AI_ENABLED", "").strip().lower() in ("1", "true", "yes")

# 兼容 OpenAI 接口的地址。国内常见：
#   https://api.deepseek.com/v1
#   https://dashscope.aliyuncs.com/compatible-mode/v1
#   https://api.moonshot.cn/v1
AI_BASE_URL = os.getenv("REVIEW_AI_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("REVIEW_AI_MODEL", "gpt-4o-mini")
AI_API_KEY = os.getenv("REVIEW_AI_KEY", "").strip()

# 请求超时（秒）
AI_TIMEOUT = 60

# 检索默认返回条数
SEARCH_TOP_K = 5

# 单次练习默认题量
QUIZ_SIZE = 5

# 每天打算复习多少条（只看进度条用，不会硬性限制你多复习）
DAILY_GOAL = 20


def ai_ready():
    """AI 功能是否可用。"""
    if not AI_API_KEY:
        return False
    return True if not AI_ENABLED else AI_ENABLED