# -*- coding: utf-8 -*-
"""
db.py —— 数据层

本项目所有 SQLite 读写都集中在这个文件里。
main.py 只调用这里的函数，不直接拼 SQL，这样代码分层清晰，也方便测试。

四张表：
    textbook        教材（用编号 book_code 定位，比如 DS-001）
    knowledge_point 知识点（一段从课件里切出来的原文）
    exercise        习题
    attempt         每次作答记录（用于统计正确率、找薄弱章节）
"""

import random
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

import srs

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "review.db"


# ---------------------------------------------------------------- 连接管理
@contextmanager
def get_conn():
    """获取数据库连接，自动提交 / 出错回滚 / 最后关闭。"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5)   # 命令行版和图形版同时开着时，别一撞就报锁
    conn.row_factory = sqlite3.Row          # 让查询结果可以按列名取值
    conn.execute("PRAGMA foreign_keys = ON")  # 打开外键约束
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- 建表
SCHEMA = """
CREATE TABLE IF NOT EXISTS textbook (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    book_code   TEXT NOT NULL UNIQUE,      -- 教材编号，期末换书就换这个
    book_name   TEXT NOT NULL,
    author      TEXT DEFAULT '',
    course_name TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_point (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    textbook_id INTEGER NOT NULL,
    chapter     TEXT DEFAULT '',
    content     TEXT NOT NULL,
    source_file TEXT DEFAULT '',
    page_no     INTEGER DEFAULT 0,
    is_key      INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL,
    ease          REAL DEFAULT 2.5,
    interval_days INTEGER DEFAULT 0,
    reps          INTEGER DEFAULT 0,
    due_date      TEXT DEFAULT '',
    last_review   TEXT DEFAULT '',
    FOREIGN KEY (textbook_id) REFERENCES textbook(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS review (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kp_id         INTEGER NOT NULL,
    grade         INTEGER NOT NULL,
    quality       INTEGER,
    interval_days INTEGER,
    ease          REAL,
    created_at    TEXT NOT NULL,
    FOREIGN KEY (kp_id) REFERENCES knowledge_point(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exercise (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    textbook_id INTEGER NOT NULL,
    kp_id       INTEGER,
    chapter     TEXT DEFAULT '',
    qtype       TEXT DEFAULT '简答',
    question    TEXT NOT NULL,
    options     TEXT DEFAULT '',
    answer      TEXT NOT NULL,
    explanation TEXT DEFAULT '',
    image       TEXT DEFAULT '',
    created_at  TEXT NOT NULL,
    FOREIGN KEY (textbook_id) REFERENCES textbook(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS attempt (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id INTEGER NOT NULL,
    user_answer TEXT DEFAULT '',
    is_correct  INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (exercise_id) REFERENCES exercise(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS paper_result (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    textbook_id INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    earned      REAL DEFAULT 0,
    full        REAL DEFAULT 100,
    correct     INTEGER DEFAULT 0,
    total       INTEGER DEFAULT 0,
    seconds     INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_kp_book ON knowledge_point(textbook_id);
CREATE INDEX IF NOT EXISTS idx_ex_book ON exercise(textbook_id);
CREATE INDEX IF NOT EXISTS idx_paper_book ON paper_result(textbook_id);
"""


# 旧版本建的数据库没有这些列，启动时补上，避免用户升级后报错
MIGRATIONS = [
    ("page_no", "INTEGER DEFAULT 0"),
    ("ease", "REAL DEFAULT 2.5"),
    ("interval_days", "INTEGER DEFAULT 0"),
    ("reps", "INTEGER DEFAULT 0"),
    ("due_date", "TEXT DEFAULT ''"),
    ("last_review", "TEXT DEFAULT ''"),
    ("question", "TEXT DEFAULT ''"),        # 卡片正面：规则生成或 AI 生成，空着就当场算
]


def _ensure_column(conn, table, column, ddl):
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


EXERCISE_MIGRATIONS = [
    ("image", "TEXT DEFAULT ''"),   # 题目配图，存相对 data/ 的路径；老库启动时补列
]


def init_db():
    """建表，重复调用不会出错；顺便给老数据库补列。"""
    with get_conn() as conn:
        conn.execute("PRAGMA journal_mode = WAL")   # 读多写少，WAL 比默认模式顺手
        conn.executescript(SCHEMA)
        for column, ddl in MIGRATIONS:
            _ensure_column(conn, "knowledge_point", column, ddl)
        for column, ddl in EXERCISE_MIGRATIONS:
            _ensure_column(conn, "exercise", column, ddl)


def today():
    return datetime.now().strftime("%Y-%m-%d")


# ---------------------------------------------------------------- 教材
def add_textbook(book_code, book_name, author="", course_name=""):
    """新增教材。编号重复时返回 False。"""
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO textbook (book_code, book_name, author, course_name, created_at)"
                " VALUES (?,?,?,?,?)",
                (book_code.strip(), book_name.strip(), author.strip(), course_name.strip(), now()),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def list_textbooks():
    with get_conn() as conn:
        return conn.execute(
            "SELECT t.*, (SELECT COUNT(*) FROM knowledge_point k WHERE k.textbook_id=t.id) AS kp_count,"
            " (SELECT COUNT(*) FROM exercise e WHERE e.textbook_id=t.id) AS ex_count"
            " FROM textbook t ORDER BY t.id"
        ).fetchall()


def get_textbook(book_code):
    """按教材编号查教材。"""
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM textbook WHERE book_code = ?", (book_code.strip(),)
        ).fetchone()


def get_textbook_by_id(textbook_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM textbook WHERE id = ?", (textbook_id,)).fetchone()


def update_textbook(book_code, **fields):
    """修改教材信息，只允许改这几个字段。"""
    allowed = {"book_name", "author", "course_name"}
    sets, values = [], []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            values.append(value)
    if not sets:
        return False
    values.append(book_code.strip())
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE textbook SET {', '.join(sets)} WHERE book_code = ?", values)
        return cur.rowcount > 0


def delete_textbook(book_code):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM textbook WHERE book_code = ?", (book_code.strip(),))
        return cur.rowcount > 0


# ---------------------------------------------------------------- 模拟卷成绩
def add_paper_result(textbook_id, earned, full, correct, total, seconds):
    """记一次模拟卷成绩：分数、对几题、用了多久。统计页按时间倒序展示。"""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO paper_result (textbook_id, created_at, earned, full,"
            " correct, total, seconds) VALUES (?,?,?,?,?,?,?)",
            (textbook_id, now(), float(earned), float(full), int(correct),
             int(total), int(seconds)),
        )


def paper_results(textbook_id, limit=10):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM paper_result WHERE textbook_id = ?"
            " ORDER BY id DESC LIMIT ?", (textbook_id, int(limit)),
        ).fetchall()


# ---------------------------------------------------------------- 知识点
def add_knowledge(textbook_id, chapter, content, source_file="", is_key=0, page_no=0):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO knowledge_point (textbook_id, chapter, content, source_file,"
            " page_no, is_key, created_at, due_date)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (textbook_id, chapter.strip(), content.strip(), source_file,
             int(page_no), int(is_key), now(), today()),
        )
        return cur.lastrowid


def add_knowledge_bulk(rows, skip_duplicates=True):
    """
    批量插入，rows 里每项是 (textbook_id, chapter, content, source_file, is_key[, page_no])。
    页面页码可以不传，默认 0。新导入的内容当天就进入复习队列。

    同一本书里内容完全相同的条目会被跳过（同一份课件重复导入不会翻倍），
    返回 (插入条数, 跳过条数)。
    """
    if not rows:
        return 0, 0
    ts = now()
    day = today()
    inserted = 0
    skipped = 0
    with get_conn() as conn:
        existing = set()
        if skip_duplicates:
            for book_id in {item[0] for item in rows}:
                for row in conn.execute(
                    "SELECT TRIM(content) AS c FROM knowledge_point WHERE textbook_id = ?",
                    (book_id,),
                ):
                    existing.add((book_id, row["c"]))

        values = []
        for item in rows:
            page = item[5] if len(item) > 5 else 0
            key = (item[0], str(item[2]).strip())
            if skip_duplicates and key in existing:
                skipped += 1
                continue
            existing.add(key)
            values.append((item[0], item[1], item[2], item[3], int(item[4]),
                           int(page), ts, day))
            inserted += 1

        if values:
            conn.executemany(
                "INSERT INTO knowledge_point (textbook_id, chapter, content, source_file,"
                " is_key, page_no, created_at, due_date) VALUES (?,?,?,?,?,?,?,?)",
                values,
            )
    return inserted, skipped


def list_knowledge(textbook_id, chapter=None):
    sql = "SELECT * FROM knowledge_point WHERE textbook_id = ?"
    args = [textbook_id]
    if chapter:
        sql += " AND chapter = ?"
        args.append(chapter)
    sql += " ORDER BY id"
    with get_conn() as conn:
        return conn.execute(sql, args).fetchall()


def get_knowledge(kp_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM knowledge_point WHERE id = ?", (kp_id,)).fetchone()


def set_key(kp_id, is_key):
    """标记 / 取消标记重点。"""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE knowledge_point SET is_key = ? WHERE id = ?", (int(is_key), kp_id)
        )
        return cur.rowcount > 0


def delete_knowledge(kp_id):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM knowledge_point WHERE id = ?", (kp_id,))
        return cur.rowcount > 0


def set_question(kp_id, question):
    """
    把卡片正面的问句写进 question 列。目前由规则生成，将来接了 AI 也写这里；
    复习时优先用这一列，空着就当场按规则算，所以不写也能用。
    """
    with get_conn() as conn:
        conn.execute("UPDATE knowledge_point SET question = ? WHERE id = ?",
                     ((question or "").strip(), kp_id))


def clear_question(textbook_id):
    """清空某本书的问句缓存，下次复习重新按当前规则生成。"""
    with get_conn() as conn:
        conn.execute("UPDATE knowledge_point SET question = '' WHERE textbook_id = ?",
                     (textbook_id,))


def update_knowledge(kp_id, chapter=None, content=None, is_key=None):
    """
    改一条知识点的归属章节或正文。只改传进来的字段，没传的保持原样。
    keyword 拼不出来，所以这里用固定字段名拼 SQL，不接收任意列名。
    """
    sets, values = [], []
    if chapter is not None:
        sets.append("chapter = ?")
        values.append(chapter.strip())
    if content is not None:
        sets.append("content = ?")
        values.append(content.strip())
        sets.append("question = ''")        # 正文改了，之前生成的问句就作废，下次重算
    if is_key is not None:
        sets.append("is_key = ?")
        values.append(int(is_key))
    if not sets:
        return False
    values.append(kp_id)
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE knowledge_point SET {', '.join(sets)} WHERE id = ?", values)
        return cur.rowcount > 0


def clear_knowledge(textbook_id):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM knowledge_point WHERE textbook_id = ?", (textbook_id,))
        return cur.rowcount


def dedupe_knowledge(textbook_id):
    """删掉内容完全重复的知识点，保留最早那条（连同它的复习进度）。返回删除条数。"""
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM knowledge_point WHERE textbook_id = ? AND id NOT IN ("
            "    SELECT MIN(id) FROM knowledge_point WHERE textbook_id = ?"
            "    GROUP BY TRIM(content))",
            (textbook_id, textbook_id),
        )
        return cur.rowcount


def chapters_of(textbook_id):
    """返回该教材下的章节及每章知识点数量。"""
    with get_conn() as conn:
        return conn.execute(
            "SELECT chapter, COUNT(*) AS cnt FROM knowledge_point"
            " WHERE textbook_id = ? GROUP BY chapter ORDER BY MIN(id)",
            (textbook_id,),
        ).fetchall()


def merge_chapters(textbook_id, aliases, target):
    """
    把几个写法不同的章节名统一成一个。
    「第3章 树」和「第三章 树与二叉树」这种，是同一章被不同课件写成了两样，
    合并后复习重点的章节表才不重复。知识点和习题一起改，返回 (改了几条知识点, 几道题)。
    """
    aliases = [name for name in dict.fromkeys(aliases) if name != target]
    if not aliases:
        return 0, 0
    marks = ",".join("?" * len(aliases))
    with get_conn() as conn:
        kp = conn.execute(
            f"UPDATE knowledge_point SET chapter = ? WHERE textbook_id = ? AND chapter IN ({marks})",
            [target, textbook_id, *aliases],
        ).rowcount
        ex = conn.execute(
            f"UPDATE exercise SET chapter = ? WHERE textbook_id = ? AND chapter IN ({marks})",
            [target, textbook_id, *aliases],
        ).rowcount
    return kp, ex


def exercise_chapters(textbook_id):
    """习题实际分布在哪些章节。
    和知识点章节不一定一致（有的一章只导了课件、还没录题），出题只认这个。
    """
    with get_conn() as conn:
        return conn.execute(
            "SELECT chapter, COUNT(*) AS cnt FROM exercise"
            " WHERE textbook_id = ? GROUP BY chapter ORDER BY MIN(id)",
            (textbook_id,),
        ).fetchall()


# ---------------------------------------------------------------- 习题
def add_exercise(textbook_id, question, answer, chapter="", qtype="简答",
                 options="", explanation="", kp_id=None, image=""):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO exercise (textbook_id, kp_id, chapter, qtype, question, options,"
            " answer, explanation, image, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (textbook_id, kp_id, chapter.strip(), qtype, question.strip(),
             options.strip(), answer.strip(), explanation.strip(), (image or "").strip(), now()),
        )
        return cur.lastrowid


def _with_chapter(sql, args, chapter):
    """把「未分章」翻成空字符串条件。

    界面下拉框里显示「未分章」，库里存的是 ''；直接拿「未分章」去等值比较
    永远查不到题，用户会以为这一章是空的。
    """
    if not chapter:
        return sql, args
    if chapter == "未分章":
        return sql + " AND TRIM(COALESCE(chapter, '')) = ''", args
    return sql + " AND chapter = ?", args + [chapter]


def list_exercises(textbook_id, chapter=None):
    sql, args = _with_chapter("SELECT * FROM exercise WHERE textbook_id = ?",
                              [textbook_id], chapter)
    sql += " ORDER BY id"
    with get_conn() as conn:
        return conn.execute(sql, args).fetchall()


def count_exercises(textbook_id, chapter=None):
    sql, args = _with_chapter("SELECT COUNT(*) AS c FROM exercise WHERE textbook_id = ?",
                              [textbook_id], chapter)
    with get_conn() as conn:
        return conn.execute(sql, args).fetchone()["c"]


def random_exercises(textbook_id, limit=5, chapter=None):
    sql, args = _with_chapter("SELECT * FROM exercise WHERE textbook_id = ?",
                              [textbook_id], chapter)
    sql += " ORDER BY RANDOM() LIMIT ?"
    args.append(int(limit))
    with get_conn() as conn:
        return conn.execute(sql, args).fetchall()


def chapter_drill(textbook_id, chapter, size=5):
    """
    章节小测选题：先挑这一章里做错过的题，再用没做错的随机补满。

    错题优先是因为"这章正确率低"基本就是被这几道拖下去的；
    补满是为了凑够题量，不然只有一道错题就变成"小测一题"了。
    """
    if chapter == "未分章":
        # 空章节在库里存的是 ''，直接当筛选条件会被当成「不过滤」
        rows = [row for row in list_exercises(textbook_id)
                if not (row["chapter"] or "").strip()]
    else:
        rows = list(list_exercises(textbook_id, chapter))
    if not rows:
        return []
    limit = max(1, int(size))
    wrong_ids = {row["id"] for row in wrong_book(textbook_id, limit=100000)}
    wrong = [row for row in rows if row["id"] in wrong_ids]
    rest = [row for row in rows if row["id"] not in wrong_ids]
    random.shuffle(wrong)
    random.shuffle(rest)
    picks = wrong[:limit]
    if len(picks) < limit:
        picks += rest[:limit - len(picks)]
    return picks


def delete_exercise(ex_id):
    """删题连作答记录一起删：留着孤立记录会让 7 天趋势和正确率对不上题量。"""
    with get_conn() as conn:
        conn.execute("DELETE FROM attempt WHERE exercise_id = ?", (ex_id,))
        cur = conn.execute("DELETE FROM exercise WHERE id = ?", (ex_id,))
        return cur.rowcount > 0


def update_exercise(ex_id, question, answer, chapter="", qtype="简答",
                    options="", explanation=""):
    """改题：题干、答案、章节、题型、选项、解析。配图不动，避免编辑一次丢一张图。"""
    with get_conn() as conn:
        conn.execute(
            "UPDATE exercise SET question = ?, answer = ?, chapter = ?, qtype = ?,"
            " options = ?, explanation = ? WHERE id = ?",
            (question.strip(), answer.strip(), chapter.strip(), qtype,
             options.strip(), explanation.strip(), ex_id),
        )


def update_exercise_image(ex_id, image):
    with get_conn() as conn:
        cur = conn.execute("UPDATE exercise SET image = ? WHERE id = ?",
                           ((image or "").strip(), ex_id))
        return cur.rowcount > 0


def update_exercise_chapter(ex_id, chapter, explanation=None):
    """改一道题的章节（顺带可改出处）。重复抽题时拿来修正旧的章节名。"""
    with get_conn() as conn:
        if explanation is None:
            cur = conn.execute("UPDATE exercise SET chapter = ? WHERE id = ?",
                               (chapter.strip(), ex_id))
        else:
            cur = conn.execute(
                "UPDATE exercise SET chapter = ?, explanation = ? WHERE id = ?",
                (chapter.strip(), explanation.strip(), ex_id))
        return cur.rowcount > 0


# ---------------------------------------------------------------- 作答记录
def record_attempt(exercise_id, user_answer, is_correct):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO attempt (exercise_id, user_answer, is_correct, created_at) VALUES (?,?,?,?)",
            (exercise_id, user_answer, int(is_correct), now()),
        )


def chapter_stats(textbook_id):
    """各章节练习情况，用于找薄弱点。"""
    with get_conn() as conn:
        return conn.execute(
            "SELECT e.chapter AS chapter, COUNT(a.id) AS total,"
            " SUM(a.is_correct) AS correct"
            " FROM attempt a JOIN exercise e ON a.exercise_id = e.id"
            " WHERE e.textbook_id = ? GROUP BY e.chapter ORDER BY e.chapter",
            (textbook_id,),
        ).fetchall()


def chapter_overview(textbook_id):
    """章节清单 + 练习情况：没做过的章节 total 记 0，也要列出来。

    只列做过的章节会让「想练但没开过头」的章节在统计页消失，
    用户就没法从表格里直接开练。
    """
    stats = {row["chapter"] or "": row for row in chapter_stats(textbook_id)}
    rows = []
    for item in exercise_chapters(textbook_id):
        key = item["chapter"] or ""
        stat = stats.get(key)
        rows.append({"chapter": key,
                     "total": stat["total"] if stat else 0,
                     "correct": stat["correct"] if stat else 0,
                     "bank": item["cnt"]})
    return rows


def wrong_book(textbook_id, limit=20):
    """
    错题本：还没「攻克」的题。

    攻克的标准是**连续答对两次**：只答对一次就移出去，很容易是蒙对的或
    刚看完答案的短期记忆，第二天再做还是不会。所以最后一次答对、但上一次
    答错的题仍然留在本子里，标成「再对一次就移出」。
    """
    with get_conn() as conn:
        return conn.execute(
            _ATTEMPT_SUMMARY_SQL
            + ") WHERE last_ok IS NOT NULL AND (last_ok = 0 OR prev_ok = 0)"
            " ORDER BY last_time DESC LIMIT ?",
            (textbook_id, int(limit)),
        ).fetchall()


# 每题最近一次 / 上一次的对错和作答内容，错题本和已攻克列表都靠它
_ATTEMPT_SUMMARY_SQL = (
    "SELECT * FROM ("
    "  SELECT e.*,"
    "    (SELECT user_answer FROM attempt WHERE exercise_id = e.id ORDER BY id DESC LIMIT 1) AS user_answer,"
    "    (SELECT created_at FROM attempt WHERE exercise_id = e.id ORDER BY id DESC LIMIT 1) AS last_time,"
    "    (SELECT is_correct FROM attempt WHERE exercise_id = e.id ORDER BY id DESC LIMIT 1) AS last_ok,"
    "    (SELECT is_correct FROM attempt WHERE exercise_id = e.id ORDER BY id DESC LIMIT 1 OFFSET 1) AS prev_ok,"
    "    (SELECT COUNT(*) FROM attempt WHERE exercise_id = e.id) AS tries"
    "  FROM exercise e WHERE e.textbook_id = ?"
)


def wrong_book_mastered(textbook_id, limit=100):
    """
    已攻克的题：最近两次都答对。

    从错题本移出去之后，题目本身不该凭空消失——期末想回头看“当时错过哪些、
    后来怎么答对的”，得有地方查。这里只读历史，不提供“放回错题本”，
    因为那等于伪造两次答错记录，进度会失真。
    """
    with get_conn() as conn:
        return conn.execute(
            _ATTEMPT_SUMMARY_SQL
            + ") WHERE last_ok = 1 AND prev_ok = 1"
            " ORDER BY last_time DESC LIMIT ?",
            (textbook_id, int(limit)),
        ).fetchall()


def revert_review(kp_id, ease, interval_days, reps, due_date, last_review):
    """
    撤销上一次复习：把调度字段写回原值，并删掉刚记进 review 的那一行。

    只用于「点错了档位」这种即时撤销，所以默认删的是这个知识点最后一条记录。
    """
    with get_conn() as conn:
        conn.execute(
            "UPDATE knowledge_point SET ease = ?, interval_days = ?, reps = ?,"
            " due_date = ?, last_review = ? WHERE id = ?",
            (ease, interval_days, reps, due_date, last_review, kp_id),
        )
        conn.execute(
            "DELETE FROM review WHERE id = ("
            "  SELECT id FROM review WHERE kp_id = ? ORDER BY id DESC LIMIT 1)",
            (kp_id,),
        )


def review_counts(days=7, textbook_id=None):
    """最近几天每天的复习条数，用来画趋势。返回 [(日期, 条数), …]，从早到晚。"""
    from datetime import date, timedelta

    end = date.today()
    start = end - timedelta(days=days - 1)
    sql = ("SELECT substr(r.created_at, 1, 10) AS day, COUNT(*) AS c"
           " FROM review r JOIN knowledge_point k ON k.id = r.kp_id"
           " WHERE substr(r.created_at, 1, 10) >= ?")
    args = [start.isoformat()]
    if textbook_id:
        sql += " AND k.textbook_id = ?"
        args.append(textbook_id)
    sql += " GROUP BY day"
    with get_conn() as conn:
        rows = {row["day"]: row["c"] for row in conn.execute(sql, args)}
    return [((start + timedelta(days=offset)).isoformat(),
             rows.get((start + timedelta(days=offset)).isoformat(), 0))
            for offset in range(days)]


def total_attempts(textbook_id=None):
    """累计作答次数与答对数。传了 textbook_id 就只算这本书，避免几本书混在一起。"""
    sql = ("SELECT COUNT(*) AS total, SUM(a.is_correct) AS correct"
           " FROM attempt a JOIN exercise e ON e.id = a.exercise_id")
    args = []
    if textbook_id:
        sql += " WHERE e.textbook_id = ?"
        args.append(textbook_id)
    with get_conn() as conn:
        row = conn.execute(sql, args).fetchone()
        return row["total"] or 0, row["correct"] or 0


# ---------------------------------------------------------------- 备份与恢复
SNAPSHOT_TABLES = ("textbook", "knowledge_point", "exercise", "attempt", "review")


def snapshot():
    """把整库五张表导成普通字典，交给 export.py 写成 JSON。"""
    with get_conn() as conn:
        return {
            table: [dict(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
            for table in SNAPSHOT_TABLES
        }


def restore_book(book, knowledge, exercises, attempts, reviews, book_code=None):
    """
    把备份里的一本书整本还原，连同复习进度和作答记录。
    编号已被占用时由调用方给一个新编号（比如加「-副本」）。返回 (新编号, 知识点数, 习题数)。
    """
    code = (book_code or book["book_code"]).strip()
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM textbook WHERE book_code = ?", (code,)).fetchone():
            return None
        cur = conn.execute(
            "INSERT INTO textbook (book_code, book_name, author, course_name, created_at)"
            " VALUES (?,?,?,?,?)",
            (code, book.get("book_name", code), book.get("author", ""),
             book.get("course_name", ""), book.get("created_at") or now()),
        )
        book_id = cur.lastrowid

        kp_map = {}
        for kp in knowledge:
            cur = conn.execute(
                "INSERT INTO knowledge_point (textbook_id, chapter, content, source_file,"
                " page_no, is_key, created_at, ease, interval_days, reps, due_date, last_review)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (book_id, kp.get("chapter", ""), kp.get("content", ""),
                 kp.get("source_file", ""), int(kp.get("page_no") or 0),
                 int(kp.get("is_key") or 0), kp.get("created_at") or now(),
                 float(kp.get("ease") or 2.5), int(kp.get("interval_days") or 0),
                 int(kp.get("reps") or 0), kp.get("due_date") or "",
                 kp.get("last_review") or ""),
            )
            kp_map[kp.get("id")] = cur.lastrowid

        ex_map = {}
        for ex in exercises:
            cur = conn.execute(
                "INSERT INTO exercise (textbook_id, kp_id, chapter, qtype, question, options,"
                " answer, explanation, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (book_id, kp_map.get(ex.get("kp_id")), ex.get("chapter", ""),
                 ex.get("qtype", "简答"), ex.get("question", ""), ex.get("options", ""),
                 ex.get("answer", ""), ex.get("explanation", ""), ex.get("created_at") or now()),
            )
            ex_map[ex.get("id")] = cur.lastrowid

        for item in attempts:
            new_id = ex_map.get(item.get("exercise_id"))
            if new_id:
                conn.execute(
                    "INSERT INTO attempt (exercise_id, user_answer, is_correct, created_at)"
                    " VALUES (?,?,?,?)",
                    (new_id, item.get("user_answer", ""), int(item.get("is_correct") or 0),
                     item.get("created_at") or now()),
                )
        for item in reviews:
            new_id = kp_map.get(item.get("kp_id"))
            if new_id:
                conn.execute(
                    "INSERT INTO review (kp_id, grade, quality, interval_days, ease, created_at)"
                    " VALUES (?,?,?,?,?,?)",
                    (new_id, int(item.get("grade") or 3), item.get("quality"),
                     item.get("interval_days"), item.get("ease"),
                     item.get("created_at") or now()),
                )
    return code, len(knowledge), len(exercises)


# ---------------------------------------------------------------- 间隔重复
def count_due(textbook_id):
    """今天该复习多少条（包括从没复习过的）。"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM knowledge_point"
            " WHERE textbook_id = ? AND (due_date = '' OR due_date <= ?)",
            (textbook_id, today()),
        ).fetchone()
        return row["c"]


def due_points(textbook_id, limit=20):
    """取出今天该复习的知识点，重点优先，其次按到期日期排。"""
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM knowledge_point"
            " WHERE textbook_id = ? AND (due_date = '' OR due_date <= ?)"
            " ORDER BY is_key DESC, due_date, id LIMIT ?",
            (textbook_id, today(), int(limit)),
        ).fetchall()


def apply_review(kp_id, grade):
    """
    记录一次复习并更新调度。
    grade：1 忘了 / 2 模糊 / 3 记得
    返回 (新间隔天数, 新 ease, 下次日期)。
    """
    kp = get_knowledge(kp_id)
    if not kp:
        return None
    ease, interval, reps, due = srs.apply(kp, grade)
    with get_conn() as conn:
        conn.execute(
            "UPDATE knowledge_point SET ease = ?, interval_days = ?, reps = ?,"
            " due_date = ?, last_review = ? WHERE id = ?",
            (ease, interval, reps, due, today(), kp_id),
        )
        conn.execute(
            "INSERT INTO review (kp_id, grade, quality, interval_days, ease, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (kp_id, int(grade), srs.QUALITY.get(int(grade), 5), interval, ease, now()),
        )
    return interval, ease, due


def streak(textbook_id):
    """
    连续学习了几天。今天还没开始复习也不算断——从昨天往前数，
    这样早上打开程序时不会看到「连续 0 天」被打击一下。
    """
    from datetime import date, timedelta

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT substr(r.created_at, 1, 10) AS day FROM review r"
            " JOIN knowledge_point k ON k.id = r.kp_id"
            " WHERE k.textbook_id = ? ORDER BY day DESC", (textbook_id,)
        ).fetchall()
    days = {row["day"] for row in rows}
    today = date.today()
    cursor = today if today.isoformat() in days else today - timedelta(days=1)
    count = 0
    while cursor.isoformat() in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


def reviewed_today(textbook_id):
    """今天已经复习过多少条（去重到知识点）。"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(DISTINCT r.kp_id) AS c FROM review r"
            " JOIN knowledge_point k ON k.id = r.kp_id"
            " WHERE k.textbook_id = ? AND substr(r.created_at, 1, 10) = ?",
            (textbook_id, today()),
        ).fetchone()
        return row["c"] or 0


def upcoming_load(textbook_id, days=7):
    """未来 N 天每天要复习多少条，用来提前看负载。"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT due_date, COUNT(*) AS c FROM knowledge_point"
            " WHERE textbook_id = ? AND due_date <> '' AND due_date >= ?"
            "   AND due_date <= date(?, '+' || ? || ' days')"
            " GROUP BY due_date ORDER BY due_date",
            (textbook_id, today(), today(), int(days)),
        ).fetchall()
        return rows


def push_back(kp_id, days=0):
    """
    把一条知识点打回复习队列。
    用在两个地方：习题做错后关联到的原文、检索时手动收藏的段落。
    days=0 表示今天就要复习，days=1 表示明天。
    连续次数和间隔清零，这样它会被当成"没掌握"重新走一遍 1 天 → 6 天 → …… 的节奏，
    而不是接着原来的长间隔往前跳。
    """
    due = (date.today() + timedelta(days=int(days))).strftime("%Y-%m-%d")
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE knowledge_point SET reps = 0, interval_days = 0, due_date = ? WHERE id = ?",
            (due, kp_id),
        )
        return cur.rowcount > 0


def progress(textbook_id):
    """整体进度：总数、已掌握（间隔 21 天以上）、在学、还没开始。"""
    rows = list_knowledge(textbook_id)
    total = len(rows)
    mastered = sum(1 for row in rows if srs.is_mastered(row))
    started = sum(1 for row in rows if row["reps"] or 0)
    return {
        "total": total,
        "mastered": mastered,
        "learning": started - mastered,
        "new": total - started,
    }


if __name__ == "__main__":
    init_db()
    print("数据库初始化完成：", DB_PATH)