# -*- coding: utf-8 -*-
"""
ai_helper.py —— 可选的大模型增强模块

核心思路（也是这个项目想解决的问题）：
    不让大模型自己去「回忆」知识，而是先用本地检索从你自己的课件里找出相关原文，
    再把原文一起发给模型，要求它只能依据这些材料解释。这样比直接问 AI 靠谱得多，
    也避免它一本正经地胡说。

只用标准库 urllib 发请求，不额外装 openai 包。
没配置密钥时，函数会返回 None，调用方自动退回本地原文展示，绝不报错中断。
"""

import json
import urllib.error
import urllib.request

import config

SYSTEM_PROMPT = (
    "你是一位严谨的课程助教。用户会给你若干段来自他自己课件的原文材料，"
    "你必须只依据这些材料回答，不允许补充材料之外的知识。"
    "如果材料不足以回答，就直接说明「材料中没有相关内容」，不要编造。"
    "回答用中文，结构清晰，讲清概念、要点和容易混淆的地方。"
)

QUIZ_PROMPT = (
    "你是一位出题老师。请依据给出的课件原文出一道考查该知识点的题目。"
    "题目要能检验是否真正理解，不要出只需要死记硬背的题。"
    "严格按以下格式输出，不要输出多余内容：\n"
    "【题目】……\n"
    "【参考答案】……\n"
    "【解析】……"
)


def _post(payload):
    """向兼容 OpenAI 的 /chat/completions 接口发请求。"""
    url = f"{config.AI_BASE_URL}/chat/completions"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.AI_API_KEY}",
        },
    )
    with urllib.request.urlopen(request, timeout=config.AI_TIMEOUT) as response:
        result = json.loads(response.read().decode("utf-8"))
    return result["choices"][0]["message"]["content"].strip()


def chat(messages, temperature=0.3):
    """底层对话调用。出错时返回 (None, 错误说明)。"""
    if not config.ai_ready():
        return None, "未配置 AI 密钥（环境变量 REVIEW_AI_KEY），已跳过 AI 功能"
    payload = {
        "model": config.AI_MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    try:
        return _post(payload), ""
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore")[:200]
        except Exception:
            pass
        return None, f"接口返回错误 {exc.code}：{detail}"
    except urllib.error.URLError as exc:
        return None, f"网络连接失败：{exc.reason}"
    except Exception as exc:
        return None, f"调用失败：{exc}"


def explain(topic, materials):
    """
    基于检索到的课件原文做讲解。
    materials: [(章节, 内容), ...]
    """
    if not materials:
        return None, "没有可用材料，无法生成讲解"

    blocks = []
    for index, (chapter, content) in enumerate(materials, start=1):
        blocks.append(f"【材料{index}｜{chapter}】\n{content}")

    user_prompt = (
        f"我想复习的知识点是：{topic}\n\n"
        f"以下是我课件中的相关原文：\n\n"
        + "\n\n".join(blocks)
        + "\n\n请依据以上材料，为我讲解这个知识点：先说明它是什么，"
        "再列出关键要点，最后指出容易出错的细节。"
    )
    return chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ])


def generate_quiz(material):
    """依据一段原文生成一道练习题，返回原始文本（含题目/答案/解析）。"""
    user_prompt = f"课件原文如下：\n\n{material}\n\n请据此出一道题。"
    return chat(
        [
            {"role": "system", "content": QUIZ_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.7,
    )


def summarize(materials):
    """把多段原文压缩成一份复习提纲。"""
    if not materials:
        return None, "没有可用材料"
    body = "\n\n".join(content for _, content in materials)
    user_prompt = (
        "以下是我课件中的多段原文，请提炼成一份复习提纲，"
        "按要点分条列出，并标出其中最容易考、最容易混的地方。\n\n" + body
    )
    return chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ])