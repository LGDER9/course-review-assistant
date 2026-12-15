# -*- coding: utf-8 -*-
"""
从课件 PPT 里把老师放的例题、练习题抽出来，批量进题库。

只认有明确题号和「解 / 答 / 解析」的块：题号开头的行当题干，答案标记之后当答案。
没有答案的题不导入——题库里的题是要判分的，答案是空的只会变成一道永远判错的题。
"""
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

import db

# 题号：例1 / 例题 3 / 练习二 / 习题 5 / 思考题 / 课堂练习 / 课后作业
_START = re.compile(
    r"^\s*[【\[]?\s*(?:例题?|练习|习题|思考题?|课堂练习|课后练习|课后作业|作业)"
    r"\s*[0-9０-９一二三四五六七八九十]*"
    r"(?:\s*[-—–－.．]\s*[0-9０-９]+)*"
    r"\s*[】\]]?\s*[．.、:：]?\s*"
)
# 「例如」「例子」「例题集」这种不是题
_NOT_START = re.compile(r"^\s*例如|^\s*例子|例题集|习题课")
_ANSWER = re.compile(
    r"^\s*[【\[]?\s*(?:解析|分析|证明|答案|解答|解|答|思路|算法|修正)"
    r"\s*[】\]]?\s*[．.、:：]?\s*"
)
_OPTION = re.compile(r"^\s*[（(]?([A-Da-d])[）)]?\s*[．.、:：]\s*")
_CALC = re.compile(r"求|计算|复杂度|证明|推导|解方程|多少")
_ENDS_QUESTION = re.compile(r"[？?]\s*$")

# 代码行：有赋值、print、import、for/if，或者行首注释。PPT 里代码常常没有「解：」。
_CODE = re.compile(
    r"^\s*(?:>>>|#|"
    r"(?:from\s+\w+\s+import|import\s+\w+|def\s+\w+|class\s+\w+|"
    r"for\s+.+\s+in\s+.+|while\s+.+|if\s+.+|elif\s+.+|else\s*:|"
    r"print\s*\(|return\b|break\b|continue\b|"
    r"[A-Za-z_]\w*\s*(?:,\s*[A-Za-z_]\w*\s*)*=[^=]|"
    r"[A-Za-z_]\w*\s*[-+*/%]?=[^=]))"
)
# 这些词说明代码是题目本身（改错、填空），不是答案
_CODE_IS_PROBLEM = re.compile(r"改正|改错|错误|填空|补全|下列程序|以下程序|运行结果|写出输出|程序的输出")
_PLACEHOLDER = re.compile(r"[？?]|这里加入代码|这里添加|添加你的代码|填入|____|＿＿")


def read_slides(path, start=None, end=None):
    """读 PPTX，返回 [(页号, [每行文字...]), ...]；start/end 是闭区间的页范围。"""
    try:
        from pptx import Presentation
    except ImportError:
        return [], "未安装 python-pptx，读不了 PPT。可执行：pip install python-pptx"
    try:
        prs = Presentation(str(path))
    except Exception as exc:
        return [], f"打开 PPT 失败：{exc}"

    slides = []
    for index, slide in enumerate(prs.slides, start=1):
        if start and index < start:
            continue
        if end and index > end:
            continue
        lines = []
        for shape in _walk_shapes(slide.shapes):
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = "".join(run.text for run in para.runs).strip()
                    if text:
                        lines.append(text)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
        if lines:
            slides.append((index, lines))
    return slides, f"读到 {len(slides)} 页文字"


def _split_marker(text):
    """"例1：求 n 的阶乘" → ("例1", "求 n 的阶乘")；只有题号的行返回 ("例1", "")。"""
    match = _START.match(text)
    if not match:
        return "", text
    return re.sub(r"\s+", "", text[:match.end()]).strip(" 　:：.、"), text[match.end():].strip()


def _qtype(question, options):
    if options:
        return "选择"
    if re.search(r"_{3,}|＿{3,}|[（(][ \u3000]+[）)]|填空", question):
        return "填空"
    if _CALC.search(question):
        return "计算"
    return "简答"


def _split_inline_answer(text):
    """"求 x。解：x=2" 这种题干和答案挤在一行的，拆成两段。"""
    match = re.search(r"(?:^|[。；;\s])[【\[]?(?:解析|解|答)[】\]]?\s*[：:]\s*", text or "")
    if not match:
        return text, ""
    return text[:match.start()].strip(" 。；;"), text[match.end():].strip()


def _answer_match(line):
    """答案标记允许写成「# 修正：」「// 解：」。"""
    candidate = re.sub(r"^\s*(?:#|//)\s*", "", line)
    return candidate, _ANSWER.match(candidate)


def find_exercises(slides):
    """
    slides 是 read_slides 的返回。返回
    [{page, label, question, answer, options, qtype, has_answer}, ...]

    一道题的边界：下一个题号行、或者本页结束。
    答案不只认「解 / 答 / 解析」：PPT 里的代码常常直接跟在题干后面，没有标记，
    所以第一行代码（赋值、print、import、for/if）也当答案起点。
    改错题、填空题的代码属于题目本身，靠「改正 / 填空 / ？」这些信号挡住。
    """
    found = []
    for page, lines in slides:
        current = None
        answer_lines = []
        answer_started = False
        # 这一页只要有「？」「这里加入代码」这类占位，代码就是题目，不是答案
        page_has_placeholder = any(_PLACEHOLDER.search(raw) for raw in lines)
        for raw in lines:
            line = raw.strip()
            if not line:
                continue

            is_start = bool(_START.match(line)) and not _NOT_START.match(line)
            label, rest = _split_marker(line)
            if is_start and (rest or label):
                # 「例题」单独一行时，题干在后面的行里
                if current:
                    found.append(_finish(current, answer_lines))
                stem_part, inline_answer = _split_inline_answer(rest)
                current = {"page": page, "label": label or "例题",
                           "stem": [stem_part] if stem_part else []}
                answer_lines = [inline_answer] if inline_answer else []
                answer_started = bool(inline_answer)
                continue

            if current is None:
                continue

            candidate, answer_match = _answer_match(line)
            if answer_match:
                tail = candidate[answer_match.end():].strip()
                if tail:
                    answer_lines.append(tail)
                    answer_started = True
                elif line.lstrip().startswith("#"):
                    answer_lines.append(line.strip())   # 保留「# 修正：」当分隔
                    answer_started = True
                else:
                    answer_started = True
                continue

            if answer_started:
                answer_lines.append(line)
                continue

            if _CODE.match(line):
                stem_so_far = "\n".join(current["stem"])
                if (_CODE_IS_PROBLEM.search(stem_so_far)
                        or page_has_placeholder
                        or _PLACEHOLDER.search(line)):
                    current["stem"].append(line)
                else:
                    answer_started = True
                    answer_lines.append(line)
                continue

            if len(current["stem"]) < 12:
                current["stem"].append(line)

        if current:
            found.append(_finish(current, answer_lines))
    return _merge_continuations(found)


def _merge_continuations(entries):
    """例2-9 的题干在第 66 页、代码在第 67 页：并成一道，答案接起来。"""
    merged = []
    for item in entries:
        if merged:
            prev = merged[-1]
            same_stem = _norm(item["question"]) and _norm(item["question"]) == _norm(prev["question"])
            if (item["page"] == prev["page"] + 1 and same_stem
                    and item["label"].replace(" ", "") == prev["label"].replace(" ", "")):
                parts = [prev["answer"], item["answer"]]
                prev["answer"] = "\n\n".join(part for part in parts if part).strip()
                prev["has_answer"] = bool(prev["answer"])
                continue
        merged.append(item)
    return merged


_WEAK_QUESTION = re.compile(
    r"^(?:练习|课堂练习|课后练习|例题?|习题|作业|课后作业|思考题?)\s*[．.、:：]?$")
_NOISE = re.compile(r"^(?:\d+\s*/\s*\d+|第\s*\d+\s*页|\d+\s*页)$")


def _clean_lines(lines, drop_table=False):
    out = []
    for raw in lines:
        line = (raw or "").replace("\xa0", " ").replace("\u3000", " ").strip()
        if not line or _NOISE.match(line):
            continue
        if drop_table and " | " in line and not _CODE.match(line):
            continue
        out.append(line)
    return out


def _finish(current, answer_lines):
    stem_lines = _clean_lines(current["stem"])
    options = []
    body = []
    for line in stem_lines:
        if _OPTION.match(line):
            options.append(line)
        elif line in {"例如", "例子", "举例"}:
            continue
        else:
            body.append(line)
    question = "\n".join(body).strip() or "\n".join(stem_lines).strip()
    if _WEAK_QUESTION.match(question) or len(_norm(question)) < 2:
        question = ""

    answer_lines = _clean_lines(answer_lines, drop_table=True)
    answer = "\n".join(answer_lines).strip()

    # 「使用 f-string 输出」这种题干太虚，用答案里的变量补成能作答的问法
    if question and re.fullmatch(r"(?:使用|用)?\s*f-?string\s*(?:格式化)?\s*输出\s*[：:]?", question):
        names = []
        for line in answer.split("\n"):
            match = re.match(r"([A-Za-z_]\w*)\s*=", line)
            if match and match.group(1) not in names:
                names.append(match.group(1))
        if names:
            question = "用 f-string 按指定格式输出 " + "、".join(names[:4])

    return {
        "page": current["page"],
        "label": current["label"],
        "question": question,
        "answer": answer,
        "options": "\n".join(options),
        "qtype": _qtype(question, options),
        "has_answer": bool(answer) and bool(question),
    }


# ---------------------------------------------------------------- 配图
_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp"}


def _walk_shapes(shapes):
    """组里的形状要钻进去，物理课件经常把图和标注打组。"""
    for shape in shapes:
        yield shape
        if getattr(shape, "shape_type", None) == 6 and hasattr(shape, "shapes"):   # GROUP
            yield from _walk_shapes(shape.shapes)


def _largest_picture(slide):
    """这一页里面积最大的图片；没有就返回 None。"""
    best = None
    best_area = 0
    for shape in _walk_shapes(slide.shapes):
        if not hasattr(shape, "image"):
            continue
        try:
            area = int(shape.width or 0) * int(shape.height or 0)
            if area > best_area:
                best, best_area = shape, area
        except Exception:
            continue
    return best


def _image_folder():
    folder = Path(db.DB_PATH).parent / "images"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _save_blob(blob, ext, folder):
    name = hashlib.sha1(blob).hexdigest()[:16] + ext
    path = folder / name
    if not path.exists():
        path.write_bytes(blob)
    return f"images/{name}"


def _export_pages(pptx_path, pages, folder, width=1600, height=900):
    """
    用本机 PowerPoint 把整页导成 PNG（图是形状拼的、公式是对象的时候，只能这样截）。
    没装 PowerPoint 或导出失败就返回空字典，调用方按“没有配图”继续，不报错。
    """
    pages = sorted({int(page) for page in pages if page})
    if not pages:
        return {}
    script = Path(tempfile.gettempdir()) / "ppt_export_slides.ps1"
    script.write_text(
        "param([string]$Pptx,[string]$Pages,[string]$OutDir,[int]$W,[int]$H)\n"
        "$ErrorActionPreference='Stop'\n"
        "$app = New-Object -ComObject PowerPoint.Application\n"
        "try { $app.Visible = $false } catch {}\n"
        "try {\n"
        "  $pres = $app.Presentations.Open($Pptx, -1, 0, 0)\n"
        "  try {\n"
        "    foreach ($p in $Pages.Split(',')) {\n"
        "      $file = Join-Path $OutDir ('page_' + $p + '.png')\n"
        "      $pres.Slides.Item([int]$p).Export($file, 'PNG', $W, $H)\n"
        "    }\n"
        "  } finally { $pres.Close() }\n"
        "} finally { $app.Quit() }\n",
        encoding="utf-8",
    )
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", str(script),
             "-Pptx", str(Path(pptx_path).resolve()),
             "-Pages", ",".join(str(page) for page in pages),
             "-OutDir", str(folder.resolve()), "-W", str(width), "-H", str(height)],
            check=True, capture_output=True, timeout=180,
        )
    except Exception:
        return {}
    found = {}
    for page in pages:
        path = folder / f"page_{page}.png"
        if path.exists() and path.stat().st_size > 0:
            found[page] = f"images/{path.name}"
    return found


def attach_images(pptx_path, entries, render_missing=True):
    """
    给每道题找配图：先用幻灯片里嵌的图片，找不到再让 PowerPoint 导整页。
    返回 (带图题数, 导了几页, 失败原因)。entries 会被就地写上 image 字段。
    """
    if not entries:
        return 0, 0, ""
    from pptx import Presentation
    try:
        prs = Presentation(str(pptx_path))
    except Exception as exc:
        return 0, 0, f"打不开 PPT：{exc}"

    folder = _image_folder()
    pages = sorted({entry["page"] for entry in entries})
    by_page = {}
    need_render = []
    for page in pages:
        if page < 1 or page > len(prs.slides):
            continue
        picture = _largest_picture(prs.slides[page - 1])
        if picture is None:
            need_render.append(page)
            continue
        try:
            blob = picture.image.blob
            ext = "." + (picture.image.ext or "").lower()
        except Exception:
            need_render.append(page)
            continue
        if ext not in _IMAGE_EXT:
            need_render.append(page)      # emf/wmf 界面显示不了，改截整页
            continue
        try:
            by_page[page] = _save_blob(blob, ext, folder)
        except Exception:
            need_render.append(page)

    rendered = _export_pages(pptx_path, need_render, folder) if render_missing else {}
    by_page.update(rendered)
    with_image = 0
    for entry in entries:
        entry["image"] = by_page.get(entry["page"], "")
        if entry["image"]:
            with_image += 1
    return with_image, len(rendered), ""


def chapter_of(path):
    """题目章节就跟着 PPT 文件名走：老师给的文件名本身就是章节（「第3章 Python语言基础」）。"""
    return Path(path).stem.strip()


def _norm(text):
    return re.sub(r"[\s，。；：、,.．:;？?！!（）()【】\[\]]", "", text or "")


def import_from_pptx(textbook_id, path, start=None, end=None, render_images=False):
    """
    抽题入库。返回统计：
    {added, duplicate, no_answer, found, pages, slides_hint, examples}
    examples 是前 5 条入库的题，给界面回显用。
    """
    slides, hint = read_slides(path, start, end)
    result = {"added": 0, "duplicate": 0, "no_answer": 0, "found": 0,
              "pages": len(slides), "slides_hint": hint, "examples": [],
              "chapter": chapter_of(path), "chapter_fixed": 0,
              "with_image": 0, "rendered_pages": 0, "image_note": "",
              "skipped": []}
    if not slides:
        return result

    entries = find_exercises(slides)
    result["found"] = len(entries)
    chapter = result["chapter"]
    existing = {_norm(row["question"]): row for row in db.list_exercises(textbook_id)}

    usable = [entry for entry in entries if entry["has_answer"] and entry["question"]]
    result["with_image"], result["rendered_pages"], result["image_note"] = attach_images(
        path, usable, render_missing=render_images)

    for entry in entries:
        if not entry["has_answer"] or not entry["question"]:
            result["no_answer"] += 1
            result["skipped"].append(f"第{entry['page']}页 {entry['label']}")
            continue
        key = _norm(entry["question"])
        explanation = f"来自 PPT 第 {entry['page']} 页 · {entry['label']}"
        if key in existing:
            # 同一道题再抽一次：不重复入库，但把以前抽乱的章节改成这次的文件名
            row = existing[key]
            changed = False
            if (row["chapter"] or "") != chapter:
                db.update_exercise_chapter(row["id"], chapter, explanation)
                result["chapter_fixed"] += 1
                changed = True
            if entry.get("image") and not (row["image"] or ""):
                db.update_exercise_image(row["id"], entry["image"])
                changed = True
            if not changed:
                result["duplicate"] += 1
            continue
        db.add_exercise(textbook_id, entry["question"], entry["answer"],
                        chapter=chapter, qtype=entry["qtype"],
                        options=entry["options"], explanation=explanation,
                        image=entry.get("image", ""))
        existing[key] = {"id": None, "chapter": chapter, "image": entry.get("image", "")}
        result["added"] += 1
        if len(result["examples"]) < 5:
            result["examples"].append(entry)
    return result