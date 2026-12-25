"""Idempotent content -> DB upsert by checksum; never touches user tables."""
from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from . import config, db
from .services import content

log = logging.getLogger("ccatprep.seed")

DIFFICULTIES = {"easy", "medium", "hard"}


def _checksum(value: Any) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _meta_get(conn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _meta_set(conn, key: str, value: str) -> None:
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def _seed_topics(conn) -> tuple[int, set[str]]:
    topics = [t for t in content.load_taxonomy().get("topics") or [] if isinstance(t, dict) and t.get("id")]
    if not topics:
        log.warning("taxonomy.yaml missing or empty; no topics seeded")
    for sort, topic in enumerate(topics):
        row = (topic["id"], topic.get("section", "A"), topic.get("group", ""), topic.get("title", topic["id"]), int(topic.get("est_minutes") or 0), sort)
        conn.execute(
            """INSERT INTO topics (id, section, group_id, title, est_minutes, sort, checksum) VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET section = excluded.section, group_id = excluded.group_id, title = excluded.title,
               est_minutes = excluded.est_minutes, sort = excluded.sort, checksum = excluded.checksum WHERE topics.checksum IS NOT excluded.checksum""",
            (*row, _checksum(row)),
        )
    if topics:  # drop topics that left the syllabus (their progress rows cascade)
        ids = {t["id"] for t in topics}
        for row in conn.execute("SELECT id FROM topics").fetchall():
            if row["id"] not in ids:
                conn.execute("DELETE FROM topics WHERE id = ?", (row["id"],))
    return len(topics), {t["id"] for t in topics}


def _valid_question(q: Any, topic_ids: set[str]) -> str | None:
    if not isinstance(q, dict):
        return "not an object"
    options = q.get("options")
    checks = [
        (isinstance(q.get("id"), str) and re.fullmatch(r"[ABC]-[a-z0-9_]+-\d{3,4}", q["id"]), "bad id"),
        (q.get("section") in ("A", "B", "C"), "bad section"),
        (q.get("topic") in topic_ids, "unknown topic"),
        (isinstance(q.get("question"), str) and q["question"].strip(), "empty question"),
        (isinstance(options, list) and len(options) == 4 and all(isinstance(o, str) for o in options), "options must be 4 strings"),
        (isinstance(q.get("answer"), int) and not isinstance(q["answer"], bool) and 0 <= q["answer"] <= 3, "answer must be 0-3"),
    ]
    for ok, message in checks:
        if not ok:
            return message
    return None


def _seed_questions(conn, topic_ids: set[str]) -> int:
    files = sorted((config.CONTENT_DIR / "questions").glob("*.json"))
    seen: set[str] = set()
    for path in files:
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("Skipping %s: %s", path.name, exc)
            continue
        if not isinstance(items, list):
            log.warning("Skipping %s: expected a JSON array", path.name)
            continue
        for q in items:
            problem = _valid_question(q, topic_ids)
            if problem:
                log.warning("Skipping a question in %s: %s", path.name, problem)
                continue
            if q["id"] in seen:
                log.warning("Duplicate question id %s in %s ignored", q["id"], path.name)
                continue
            seen.add(q["id"])
            difficulty = q.get("difficulty") if q.get("difficulty") in DIFFICULTIES else "medium"
            conn.execute(
                """INSERT INTO questions (id, section, topic, difficulty, question, options_json, answer, explanation, high_yield, tags_json, checksum)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET section = excluded.section, topic = excluded.topic, difficulty = excluded.difficulty,
                   question = excluded.question, options_json = excluded.options_json, answer = excluded.answer,
                   explanation = excluded.explanation, high_yield = excluded.high_yield, tags_json = excluded.tags_json,
                   checksum = excluded.checksum WHERE questions.checksum IS NOT excluded.checksum""",
                (q["id"], q["section"], q["topic"], difficulty, q["question"], json.dumps(q["options"], ensure_ascii=False), q["answer"],
                 str(q.get("explanation") or ""), 1 if q.get("high_yield") else 0, json.dumps(q.get("tags") or [], ensure_ascii=False), _checksum(q)),
            )
    if not files:
        log.warning("No question files yet; questions not seeded")
    elif seen:
        # Retired questions go away so that practice, bookmarks and analytics only ever show the current bank.
        stale = [r["id"] for r in conn.execute("SELECT id FROM questions").fetchall() if r["id"] not in seen]
        for qid in stale:
            conn.execute("DELETE FROM bookmarks WHERE question_id = ?", (qid,))
            conn.execute("DELETE FROM questions WHERE id = ?", (qid,))
        if stale:
            log.info("Retired %d questions no longer in content", len(stale))
    return len(seen)


def _repeat_map(data: dict[str, Any]) -> dict[str, str]:
    """question id -> repeat_of ('' when unknown) for whichever repeat encoding the mock builder wrote."""
    found: dict[str, str] = {}

    def add(item: Any, fallback: str = "") -> None:
        if isinstance(item, str):
            found[item] = fallback
        elif isinstance(item, dict):
            qid = item.get("id") or item.get("question_id")
            if qid:
                found[str(qid)] = str(item.get("repeat_of") or item.get("from") or fallback)

    for key in ("repeats", "repeat_ids"):
        value = data.get(key)
        if isinstance(value, dict):
            for k, v in value.items():
                if isinstance(v, list):
                    for item in v:
                        add(item)
                elif isinstance(v, str):
                    found[k] = v
                else:
                    found[k] = ""
        elif isinstance(value, list):
            for item in value:
                add(item)
    for items in (data.get("sections") or {}).values():
        for item in items or []:
            if isinstance(item, dict) and item.get("is_repeat"):
                add(item)
    return found


def _mock_ids(items: Any) -> list[str]:
    return [i if isinstance(i, str) else str(i.get("id") or i.get("question_id") or "") for i in items or []]


def _seed_mocks(conn) -> int:
    files = sorted((config.CONTENT_DIR / "mocks").glob("mock_*.json"))
    count = 0
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("Skipping %s: %s", path.name, exc)
            continue
        sections = data.get("sections") if isinstance(data, dict) else None
        if not isinstance(sections, dict):
            log.warning("Skipping %s: no sections", path.name)
            continue
        mock_id = str(data.get("id") or path.stem)
        number = re.search(r"(\d+)", path.stem)
        day = int(data.get("day") or (number.group(1) if number else 0))
        sum_key = f"mock_checksum:{mock_id}"
        digest = _checksum([data, "repeat-needs-earlier-mock-v2"])
        count += 1
        if _meta_get(conn, sum_key) == digest:
            continue
        # Mock 1's designated seeds have no earlier source, so they are first appearances (is_repeat=0); its repeat_pct still states the seed share from report.json.
        repeats = _repeat_map(data)
        repeat_count = int(data.get("repeat_count", len(repeats)) or 0)
        repeat_pct = data.get("repeat_pct")
        repeat_pct = float(repeat_pct) if isinstance(repeat_pct, (int, float)) else repeat_count / 100
        stats = {k: v for k, v in data.items() if k not in ("sections", "repeats", "repeat_ids")}
        conn.execute(
            """INSERT INTO mocks (id, day, title, repeat_count, repeat_pct, stats_json) VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET day = excluded.day, title = excluded.title, repeat_count = excluded.repeat_count,
               repeat_pct = excluded.repeat_pct, stats_json = excluded.stats_json""",
            (mock_id, day, str(data.get("title") or f"Mock Test {day:02d}"), repeat_count, repeat_pct, json.dumps(stats, ensure_ascii=False, default=str)),
        )
        conn.execute("DELETE FROM mock_questions WHERE mock_id = ?", (mock_id,))
        for section in ("A", "B"):
            for position, qid in enumerate(_mock_ids(sections.get(section))):
                if not qid:
                    continue
                conn.execute(
                    "INSERT OR REPLACE INTO mock_questions (mock_id, section, position, question_id, is_repeat, repeat_of) VALUES (?, ?, ?, ?, ?, ?)",
                    (mock_id, section, position, qid, 1 if repeats.get(qid) else 0, repeats.get(qid) or None),
                )
        _meta_set(conn, sum_key, digest)
    if not files:
        log.warning("No mock files yet; mocks not seeded")
    return count


def _seed_plan(conn) -> int:
    days = content.load_plan_days()
    if not days:
        log.warning("plan.yaml missing or empty; plan not seeded")
    for day in days:
        conn.execute(
            "INSERT INTO plan_days (day, title, payload_json) VALUES (?, ?, ?) ON CONFLICT(day) DO UPDATE SET title = excluded.title, payload_json = excluded.payload_json",
            (day["day"], str(day.get("title") or f"Day {day['day']}"), json.dumps(day, ensure_ascii=False, default=str)),
        )
    return len(days)


def seed_all() -> dict[str, int]:
    with db.tx() as conn:
        conn.execute("INSERT OR IGNORE INTO profile (id, created_at) VALUES (1, ?)", (db.now_iso(),))
        topic_count, topic_ids = _seed_topics(conn)
        counts = {
            "topics": topic_count,
            "questions": _seed_questions(conn, topic_ids),
            "mocks": _seed_mocks(conn),
            "plan_days": _seed_plan(conn),
        }
    log.info("Seeded content: %s", counts)
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db.init_db()
    print(json.dumps(seed_all()))
