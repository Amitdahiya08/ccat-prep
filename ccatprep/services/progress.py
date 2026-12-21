"""Topic status, quiz scoring, streaks, weak topics and dashboard aggregation."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from .. import db
from . import content

WEAK_ACCURACY = 0.6
WEAK_MIN_ATTEMPTS = 5
PLAN_DAYS = 20


def today_str() -> str:
    return date.today().isoformat()


def log_activity(minutes: int = 0, questions: int = 0, topic: str | None = None, conn: sqlite3.Connection | None = None) -> None:
    """Add to today's activity row; pass `conn` when already inside a transaction."""
    sql = """INSERT INTO activity_log (day, minutes, questions_answered, topics_touched) VALUES (?, ?, ?, ?)
             ON CONFLICT(day) DO UPDATE SET minutes = minutes + excluded.minutes,
             questions_answered = questions_answered + excluded.questions_answered,
             topics_touched = topics_touched + excluded.topics_touched"""
    args = (today_str(), max(0, int(minutes)), max(0, int(questions)), 1 if topic else 0)
    if conn is not None:
        conn.execute(sql, args)
        return
    with db.tx() as own:
        own.execute(sql, args)


def compute_streaks(active_days: set[date], today: date) -> tuple[int, int]:
    """(current, longest); the current run survives until a whole day is missed."""
    if not active_days:
        return 0, 0
    longest = run = 0
    previous: date | None = None
    for day in sorted(active_days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    anchor = today if today in active_days else today - timedelta(days=1)
    current = 0
    while anchor in active_days:
        current += 1
        anchor -= timedelta(days=1)
    return current, longest


def streaks(conn: sqlite3.Connection) -> tuple[int, int]:
    rows = conn.execute("SELECT day FROM activity_log WHERE minutes > 0 OR questions_answered > 0").fetchall()
    days: set[date] = set()
    for row in rows:
        try:
            days.add(date.fromisoformat(row["day"]))
        except ValueError:
            continue
    return compute_streaks(days, date.today())


def _local_day(iso: str | None) -> date | None:
    try:
        return datetime.fromisoformat(iso).astimezone().date() if iso else None
    except ValueError:
        return None


def visit_topic(conn: sqlite3.Connection, topic_id: str) -> None:
    """Visiting moves not_started to in_progress and never downgrades completed."""
    now = db.now_iso()
    row = conn.execute("SELECT status, last_visited FROM topic_progress WHERE topic_id = ?", (topic_id,)).fetchone()
    if row is None:
        conn.execute("INSERT INTO topic_progress (topic_id, status, last_visited) VALUES (?, 'in_progress', ?)", (topic_id, now))
        log_activity(topic=topic_id, conn=conn)
        return
    first_today = _local_day(row["last_visited"]) != date.today()
    status = "in_progress" if row["status"] == "not_started" else row["status"]
    conn.execute("UPDATE topic_progress SET status = ?, last_visited = ? WHERE topic_id = ?", (status, now, topic_id))
    if first_today:
        log_activity(topic=topic_id, conn=conn)


def set_status(conn: sqlite3.Connection, topic_id: str, status: str) -> dict[str, Any]:
    now = db.now_iso()
    completed_at = now if status == "completed" else None
    conn.execute(
        """INSERT INTO topic_progress (topic_id, status, last_visited, completed_at) VALUES (?, ?, ?, ?)
           ON CONFLICT(topic_id) DO UPDATE SET status = excluded.status, last_visited = excluded.last_visited,
           completed_at = CASE WHEN excluded.status = 'completed' THEN COALESCE(topic_progress.completed_at, excluded.completed_at) ELSE NULL END""",
        (topic_id, status, now, completed_at),
    )
    return get_progress(conn, topic_id)


def get_progress(conn: sqlite3.Connection, topic_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT status, quiz_best, quiz_attempts, last_visited, completed_at FROM topic_progress WHERE topic_id = ?", (topic_id,)).fetchone()
    if row is None:
        return {"status": "not_started", "quiz_best": None, "quiz_attempts": 0, "last_visited": None, "completed_at": None}
    return dict(row)


def score_answers(conn: sqlite3.Connection, question_ids: list[str], answers: dict[str, Any]) -> dict[str, Any]:
    """Grade `answers` against `question_ids`; unanswered counts as wrong."""
    marks = ",".join("?" * len(question_ids))
    rows = {r["id"]: r for r in conn.execute(f"SELECT id, topic, answer, explanation FROM questions WHERE id IN ({marks})", question_ids)} if question_ids else {}
    results, score = [], 0
    for qid in question_ids:
        row = rows.get(qid)
        if row is None:
            continue
        picked = answers.get(qid)
        correct = isinstance(picked, int) and not isinstance(picked, bool) and picked == row["answer"]
        score += 1 if correct else 0
        results.append({"id": qid, "topic": row["topic"], "selected": picked if isinstance(picked, int) else None,
                        "correct": correct, "answer": row["answer"], "explanation": row["explanation"]})
    return {"score": score, "total": len(results), "results": results}


def record_quiz(conn: sqlite3.Connection, topic_id: str, graded: dict[str, Any]) -> None:
    now = db.now_iso()
    conn.execute("INSERT INTO quiz_attempts (topic_id, score, total, created_at) VALUES (?, ?, ?, ?)", (topic_id, graded["score"], graded["total"], now))
    percent = round(100 * graded["score"] / graded["total"]) if graded["total"] else 0
    conn.execute(
        """INSERT INTO topic_progress (topic_id, status, quiz_best, quiz_attempts, last_visited) VALUES (?, 'in_progress', ?, 1, ?)
           ON CONFLICT(topic_id) DO UPDATE SET quiz_best = MAX(COALESCE(topic_progress.quiz_best, 0), excluded.quiz_best),
           quiz_attempts = topic_progress.quiz_attempts + 1, last_visited = excluded.last_visited,
           status = CASE WHEN topic_progress.status = 'not_started' THEN 'in_progress' ELSE topic_progress.status END""",
        (topic_id, percent, now),
    )
    log_activity(questions=graded["total"], conn=conn)


def record_practice(conn: sqlite3.Connection, graded: dict[str, Any]) -> None:
    """Feed practice answers into weak-topic stats without touching topic quiz progress."""
    per_topic: dict[str, list[int]] = {}
    for item in graded["results"]:
        if item["selected"] is None:
            continue
        stats = per_topic.setdefault(item["topic"], [0, 0])
        stats[0] += 1 if item["correct"] else 0
        stats[1] += 1
    now = db.now_iso()
    for topic, (score, total) in per_topic.items():
        conn.execute("INSERT INTO quiz_attempts (topic_id, score, total, created_at) VALUES (?, ?, ?, ?)", (topic, score, total, now))
    log_activity(questions=sum(t for _, t in per_topic.values()), conn=conn)


def weak_topics(conn: sqlite3.Connection, limit: int | None = None) -> list[dict[str, Any]]:
    """Topics under 60% over >= 5 answered questions across quizzes, practice and submitted mocks."""
    totals: dict[str, list[int]] = {}
    for row in conn.execute("SELECT topic_id, SUM(score) AS c, SUM(total) AS t FROM quiz_attempts GROUP BY topic_id"):
        totals.setdefault(row["topic_id"], [0, 0])
        totals[row["topic_id"]][0] += row["c"] or 0
        totals[row["topic_id"]][1] += row["t"] or 0
    mock_sql = """SELECT q.topic AS topic_id, SUM(CASE WHEN a.selected = q.answer THEN 1 ELSE 0 END) AS c, COUNT(*) AS t
                  FROM attempt_answers a JOIN attempts at ON at.id = a.attempt_id JOIN questions q ON q.id = a.question_id
                  WHERE at.status != 'in_progress' AND a.selected IS NOT NULL GROUP BY q.topic"""
    for row in conn.execute(mock_sql):
        totals.setdefault(row["topic_id"], [0, 0])
        totals[row["topic_id"]][0] += row["c"] or 0
        totals[row["topic_id"]][1] += row["t"] or 0
    titles = {r["id"]: r for r in conn.execute("SELECT id, title, section FROM topics")}
    weak = []
    for topic_id, (correct, total) in totals.items():
        if total < WEAK_MIN_ATTEMPTS or correct / total >= WEAK_ACCURACY:
            continue
        info = titles.get(topic_id)
        weak.append({"topic_id": topic_id, "title": info["title"] if info else topic_id, "section": info["section"] if info else None,
                     "accuracy": round(100 * correct / total, 1), "correct": correct, "attempts": total})
    weak.sort(key=lambda w: (w["accuracy"], -w["attempts"]))
    return weak[:limit] if limit else weak


def section_rings(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    sections = {s["id"]: s for s in content.load_taxonomy().get("sections") or [] if isinstance(s, dict)}
    rows = conn.execute(
        """SELECT t.section, COUNT(*) AS total,
                  SUM(CASE WHEN p.status = 'completed' THEN 1 ELSE 0 END) AS completed,
                  SUM(CASE WHEN p.status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress
           FROM topics t LEFT JOIN topic_progress p ON p.topic_id = t.id GROUP BY t.section ORDER BY t.section"""
    ).fetchall()
    return [{"section": r["section"], "title": (sections.get(r["section"]) or {}).get("title", r["section"]), "total": r["total"],
             "completed": r["completed"] or 0, "in_progress": r["in_progress"] or 0,
             "percent": round(100 * (r["completed"] or 0) / r["total"]) if r["total"] else 0} for r in rows]


def next_mock(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT m.id, m.day, m.title, m.repeat_pct,
                  (SELECT id FROM attempts WHERE mock_id = m.id AND status = 'in_progress' ORDER BY id DESC LIMIT 1) AS open_attempt
           FROM mocks m WHERE NOT EXISTS (SELECT 1 FROM attempts a WHERE a.mock_id = m.id AND a.status != 'in_progress')
           ORDER BY m.day, m.id LIMIT 1"""
    ).fetchone()
    if row is None:
        return None
    return {"id": row["id"], "day": row["day"], "title": row["title"], "repeat_pct": row["repeat_pct"],
            "status": "in_progress" if row["open_attempt"] else "new", "last_attempt_id": row["open_attempt"]}


def plan_state(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    done = {(r["day"], r["task_key"]) for r in conn.execute("SELECT day, task_key FROM plan_progress WHERE done = 1")}
    days = []
    for row in conn.execute("SELECT day, title, payload_json FROM plan_days ORDER BY day"):
        payload = json.loads(row["payload_json"])
        tasks = content.plan_tasks(payload)
        for task in tasks:
            task["done"] = (row["day"], task["key"]) in done
        payload.update({"day": row["day"], "title": row["title"], "tasks": tasks,
                        "done_count": sum(1 for t in tasks if t["done"]), "total": len(tasks)})
        days.append(payload)
    return days


def current_plan_day(conn: sqlite3.Connection) -> int:
    created = conn.execute("SELECT created_at FROM profile WHERE id = 1").fetchone()
    try:
        started = datetime.fromisoformat(created["created_at"]).astimezone().date()
    except (TypeError, ValueError):
        started = date.today()
    return max(1, min(PLAN_DAYS, (date.today() - started).days + 1))


def today_plan(conn: sqlite3.Connection) -> dict[str, Any] | None:
    days = plan_state(conn)
    if not days:
        return None
    calendar_day = current_plan_day(conn)
    behind = [d for d in days if d["day"] <= calendar_day and d["total"] and d["done_count"] < d["total"]]
    pick = behind[0] if behind else next((d for d in days if d["day"] == calendar_day), days[-1])
    return pick


def days_to_exam(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT exam_date FROM profile WHERE id = 1").fetchone()
    try:
        return (date.fromisoformat(row["exam_date"]) - date.today()).days if row and row["exam_date"] else None
    except ValueError:
        return None


def dashboard(conn: sqlite3.Connection) -> dict[str, Any]:
    current, longest = streaks(conn)
    recent = conn.execute(
        """SELECT a.id, a.mock_id, m.title, a.status, a.started_at, a.submitted_at, a.total_score, a.total_max
           FROM attempts a JOIN mocks m ON m.id = a.mock_id ORDER BY a.id DESC LIMIT 5"""
    ).fetchall()
    today_row = conn.execute("SELECT minutes, questions_answered FROM activity_log WHERE day = ?", (today_str(),)).fetchone()
    return {
        "progress": section_rings(conn),
        "streak": current,
        "longest_streak": longest,
        "next_mock": next_mock(conn),
        "weak_topics": weak_topics(conn, limit=5),
        "recent_attempts": [dict(r) for r in recent],
        "today_plan": today_plan(conn),
        "days_to_exam": days_to_exam(conn),
        "today_activity": {"minutes": today_row["minutes"] if today_row else 0, "questions_answered": today_row["questions_answered"] if today_row else 0},
    }
