"""Exam engine: attempts, server-authoritative section deadlines, lazy expiry, violations."""
from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import yaml
from fastapi import HTTPException

from .. import config, db
from . import scoring

SECTIONS = ("A", "B")
DEFAULT_SECTION_MINUTES = 60.0
MAX_TIME_DELTA = 3600

INSTRUCTIONS = [
    "The paper has two sections, A and B, with 50 multiple-choice questions each.",
    "Each section is timed separately and the clock runs on the server, so refreshing or reopening the page never adds time.",
    "Section A must be submitted (or must expire) before Section B starts; you cannot go back to Section A.",
    "Marking: +3 for a correct answer, -1 for a wrong answer, 0 if left unattempted. Each section is worth 150 marks.",
    "Switching tabs, leaving fullscreen or similar actions are recorded as violations; reaching the limit submits the whole attempt.",
    "When a section's time is over it is submitted automatically with the answers saved so far.",
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="microseconds")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


@lru_cache(maxsize=1)
def _taxonomy_exam() -> dict[str, Any]:
    try:
        data = yaml.safe_load((config.CONTENT_DIR / "taxonomy.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return data


def _section_minutes() -> float:
    raw = os.environ.get("CCATPREP_SECTION_MINUTES", "")
    try:
        override = float(raw)
        if override > 0:
            return override
    except ValueError:
        pass
    return float((_taxonomy_exam().get("exam") or {}).get("minutes_per_section") or DEFAULT_SECTION_MINUTES)


def _blueprint() -> dict[str, Any]:
    return _taxonomy_exam().get("mock_blueprint") or {}


def _fail(status: int, detail: str) -> HTTPException:
    return HTTPException(status_code=status, detail=detail)


def _log_activity(conn: sqlite3.Connection | None = None, **kwargs: int) -> None:
    try:
        from . import progress
        progress.log_activity(conn=conn, **kwargs)
    except Exception:  # noqa: BLE001 - activity logging must never break an exam call
        pass


# ---------- loading ----------

def _attempt_row(conn: sqlite3.Connection, attempt_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
    if row is None:
        raise _fail(404, "Attempt not found.")
    return row


def _max_violations(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT max_violations FROM profile WHERE id = 1").fetchone()
    return int(row["max_violations"]) if row else 3


def _mock_questions(conn: sqlite3.Connection, mock_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT mq.section, mq.position, mq.is_repeat, mq.repeat_of, q.id, q.topic, q.question, q.options_json,
                  q.answer, q.explanation, q.high_yield
           FROM mock_questions mq JOIN questions q ON q.id = mq.question_id
           WHERE mq.mock_id = ? ORDER BY mq.section, mq.position""",
        (mock_id,),
    ).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["id"], "section": r["section"], "topic": r["topic"], "question": r["question"],
            "options": json.loads(r["options_json"]), "answer": r["answer"], "explanation": r["explanation"],
            "high_yield": bool(r["high_yield"]), "position": r["position"], "is_repeat": bool(r["is_repeat"]),
            "earlier_mocks": [m.strip() for m in (r["repeat_of"] or "").split(",") if m.strip()],
        })
    return out


def _answers(conn: sqlite3.Connection, attempt_id: int) -> dict[str, dict[str, Any]]:
    rows = conn.execute("SELECT * FROM attempt_answers WHERE attempt_id = ?", (attempt_id,)).fetchall()
    return {r["question_id"]: {"selected": r["selected"], "marked": bool(r["marked"]), "visited": bool(r["visited"]), "time_spent": r["time_spent"]} for r in rows}


def _section_rows(conn: sqlite3.Connection, attempt_id: int) -> dict[str, sqlite3.Row]:
    rows = conn.execute("SELECT * FROM attempt_sections WHERE attempt_id = ?", (attempt_id,)).fetchall()
    return {r["section"]: r for r in rows}


def _open_section(conn: sqlite3.Connection, attempt_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM attempt_sections WHERE attempt_id = ? AND submitted_at IS NULL ORDER BY section LIMIT 1", (attempt_id,)
    ).fetchone()


# ---------- lifecycle ----------

def _start_section(conn: sqlite3.Connection, attempt_id: int, section: str, now: datetime) -> None:
    ends = now + timedelta(minutes=_section_minutes())
    conn.execute(
        "INSERT INTO attempt_sections (attempt_id, section, started_at, ends_at) VALUES (?, ?, ?, ?)",
        (attempt_id, section, _iso(now), _iso(ends)),
    )


def _score_into_section(conn: sqlite3.Connection, attempt: sqlite3.Row, section: str, now: datetime) -> None:
    questions = [q for q in _mock_questions(conn, attempt["mock_id"]) if q["section"] == section]
    result = scoring.score_section(questions, _answers(conn, attempt["id"]))
    conn.execute(
        """UPDATE attempt_sections SET submitted_at = COALESCE(submitted_at, ?), score = ?, correct = ?, wrong = ?, unattempted = ?
           WHERE attempt_id = ? AND section = ?""",
        (_iso(now), result["score"], result["correct"], result["wrong"], result["unattempted"], attempt["id"], section),
    )


def _violation_list(conn: sqlite3.Connection, attempt_id: int) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT kind, detail, created_at FROM violations WHERE attempt_id = ? ORDER BY id", (attempt_id,)).fetchall()
    return [{"kind": r["kind"], "detail": r["detail"], "at": r["created_at"]} for r in rows]


def _finalize(conn: sqlite3.Connection, attempt_id: int, status: str, now: datetime) -> None:
    attempt = _attempt_row(conn, attempt_id)
    existing = _section_rows(conn, attempt_id)
    for section in SECTIONS:
        if section not in existing:
            # A section never started is closed with nothing attempted.
            conn.execute("INSERT INTO attempt_sections (attempt_id, section, submitted_at) VALUES (?, ?, ?)", (attempt_id, section, _iso(now)))
        _score_into_section(conn, attempt, section, now)
    questions = _mock_questions(conn, attempt["mock_id"])
    answers = _answers(conn, attempt_id)
    sections = {s: scoring.score_section([q for q in questions if q["section"] == s], answers) for s in SECTIONS}
    result = scoring.build_result(sections, questions, answers, _violation_list(conn, attempt_id))
    for item in result["review"]:
        item["marked"] = bool((answers.get(item["id"]) or {}).get("marked"))
    conn.execute(
        "UPDATE attempts SET status = ?, submitted_at = ?, total_score = ?, total_max = ?, result_json = ? WHERE id = ?",
        (status, _iso(now), result["total"]["score"], result["total"]["max"], json.dumps(result), attempt_id),
    )
    minutes = result["time"]["total_seconds"] // 60
    _log_activity(conn, minutes=int(minutes))


def expire_if_needed(conn: sqlite3.Connection, attempt_id: int) -> None:
    """Auto-submit any section whose server deadline has passed (and the attempt after B)."""
    now = _now()
    for _ in range(len(SECTIONS) + 1):
        attempt = _attempt_row(conn, attempt_id)
        if attempt["status"] != "in_progress":
            return
        section = _open_section(conn, attempt_id)
        if section is None or _parse(section["ends_at"]) > now:
            return
        deadline = _parse(section["ends_at"])
        if section["section"] == "A":
            # B's clock runs from A's real end, not from whenever someone next asks.
            _score_into_section(conn, attempt, "A", deadline)
            _start_section(conn, attempt_id, "B", deadline)
        else:
            _finalize(conn, attempt_id, "auto_submitted", deadline)
            return


def locked_question_ids(conn: sqlite3.Connection) -> set[str]:
    """Questions of any open attempt: their keys stay hidden until it ends."""
    for row in conn.execute("SELECT id FROM attempts WHERE status = 'in_progress'").fetchall():
        expire_if_needed(conn, row["id"])
    rows = conn.execute(
        "SELECT DISTINCT mq.question_id FROM mock_questions mq JOIN attempts a ON a.mock_id = mq.mock_id WHERE a.status = 'in_progress'"
    ).fetchall()
    return {r["question_id"] for r in rows}


def _require_active(conn: sqlite3.Connection, attempt_id: int) -> sqlite3.Row:
    expire_if_needed(conn, attempt_id)
    attempt = _attempt_row(conn, attempt_id)
    if attempt["status"] != "in_progress":
        raise _fail(409, "This attempt has already ended.")
    return attempt


# ---------- mocks ----------

def list_mocks() -> list[dict[str, Any]]:
    with db.tx() as conn:
        mocks = conn.execute("SELECT * FROM mocks ORDER BY day, id").fetchall()
        for row in conn.execute("SELECT id FROM attempts WHERE status = 'in_progress'").fetchall():
            expire_if_needed(conn, row["id"])
        out = []
        for m in mocks:
            attempts = conn.execute("SELECT id, status, total_score FROM attempts WHERE mock_id = ? ORDER BY id DESC", (m["id"],)).fetchall()
            done = [a for a in attempts if a["status"] != "in_progress" and a["total_score"] is not None]
            status = "in_progress" if any(a["status"] == "in_progress" for a in attempts) else ("completed" if done else "new")
            out.append({
                "id": m["id"], "day": m["day"], "title": m["title"], "status": status,
                "best_score": max((a["total_score"] for a in done), default=None),
                "last_attempt_id": attempts[0]["id"] if attempts else None,
                "repeat_pct": m["repeat_pct"],
            })
        return out


def get_mock(mock_id: str) -> dict[str, Any]:
    with db.tx() as conn:
        m = conn.execute("SELECT * FROM mocks WHERE id = ?", (mock_id,)).fetchone()
        if m is None:
            raise _fail(404, "Mock not found.")
        counts = {s: n for s, n in conn.execute("SELECT section, COUNT(*) FROM mock_questions WHERE mock_id = ? GROUP BY section", (mock_id,)).fetchall()}
        open_attempt = conn.execute("SELECT id FROM attempts WHERE mock_id = ? AND status = 'in_progress'", (mock_id,)).fetchone()
        if open_attempt:
            expire_if_needed(conn, open_attempt["id"])
            open_attempt = conn.execute("SELECT id FROM attempts WHERE mock_id = ? AND status = 'in_progress'", (mock_id,)).fetchone()
        minutes = _section_minutes()
        bp = _blueprint()
        return {
            "id": m["id"], "day": m["day"], "title": m["title"], "repeat_pct": m["repeat_pct"],
            "instructions": INSTRUCTIONS,
            "sections": [{"id": s, "questions": counts.get(s, 0), "minutes": minutes, "max_marks": scoring.SECTION_MAX} for s in SECTIONS],
            "blueprint": {"A": bp.get("section_A") or {}, "B": bp.get("section_B") or {}},
            "marking": {"correct": scoring.MARKS_CORRECT, "wrong": scoring.MARKS_WRONG, "unattempted": 0},
            "in_progress_attempt_id": open_attempt["id"] if open_attempt else None,
        }


def start_attempt(mock_id: str) -> dict[str, Any]:
    with db.tx() as conn:
        if conn.execute("SELECT 1 FROM mocks WHERE id = ?", (mock_id,)).fetchone() is None:
            raise _fail(404, "Mock not found.")
        open_attempt = conn.execute("SELECT id FROM attempts WHERE mock_id = ? AND status = 'in_progress'", (mock_id,)).fetchone()
        if open_attempt:
            expire_if_needed(conn, open_attempt["id"])
            still = conn.execute("SELECT id FROM attempts WHERE id = ? AND status = 'in_progress'", (open_attempt["id"],)).fetchone()
            if still:
                return {"attempt_id": still["id"], "resumed": True}
        if conn.execute("SELECT 1 FROM mock_questions WHERE mock_id = ?", (mock_id,)).fetchone() is None:
            raise _fail(409, "This mock has no questions yet.")
        now = _now()
        cur = conn.execute("INSERT INTO attempts (mock_id, status, started_at) VALUES (?, 'in_progress', ?)", (mock_id, _iso(now)))
        attempt_id = int(cur.lastrowid)
        _start_section(conn, attempt_id, "A", now)
        return {"attempt_id": attempt_id, "resumed": False}


# ---------- attempt state ----------

def get_attempt(attempt_id: int) -> dict[str, Any]:
    with db.tx() as conn:
        expire_if_needed(conn, attempt_id)
        attempt = _attempt_row(conn, attempt_id)
        now = _now()
        base = {
            "attempt_id": attempt_id, "mock_id": attempt["mock_id"], "status": attempt["status"], "server_now": _iso(now),
            "max_violations": _max_violations(conn), "violation_count": attempt["violation_count"],
        }
        section = _open_section(conn, attempt_id) if attempt["status"] == "in_progress" else None
        if section is None:
            return {**base, "section": None, "ends_at": None, "seconds_left": 0, "questions": [], "answers": {}}
        sec = section["section"]
        ends = _parse(section["ends_at"])
        questions = [
            {"id": q["id"], "topic": q["topic"], "question": q["question"], "options": q["options"], "position": q["position"]}
            for q in _mock_questions(conn, attempt["mock_id"]) if q["section"] == sec
        ]
        ids = {q["id"] for q in questions}
        answers = {qid: a for qid, a in _answers(conn, attempt_id).items() if qid in ids}
        return {
            **base, "section": sec, "ends_at": section["ends_at"],
            "seconds_left": max(0, math.ceil((ends - now).total_seconds())),
            "section_minutes": _section_minutes(), "questions": questions, "answers": answers,
        }


def save_answer(attempt_id: int, question_id: str, fields: dict[str, Any], time_spent_delta: int) -> dict[str, Any]:
    with db.tx() as conn:
        attempt = _require_active(conn, attempt_id)
        section = _open_section(conn, attempt_id)
        in_section = conn.execute(
            "SELECT 1 FROM mock_questions WHERE mock_id = ? AND section = ? AND question_id = ?",
            (attempt["mock_id"], section["section"], question_id),
        ).fetchone()
        if in_section is None:
            raise _fail(409, "That question is not part of the section that is open now.")
        current = conn.execute("SELECT * FROM attempt_answers WHERE attempt_id = ? AND question_id = ?", (attempt_id, question_id)).fetchone()
        selected = fields["selected"] if "selected" in fields else (current["selected"] if current else None)
        if selected is not None and selected not in (0, 1, 2, 3):
            raise _fail(422, "selected must be 0-3 or null.")
        marked = int(bool(fields["marked"])) if "marked" in fields else (current["marked"] if current else 0)
        visited = int(bool(fields["visited"])) if "visited" in fields else (current["visited"] if current else 0)
        spent = (current["time_spent"] if current else 0) + max(0, min(int(time_spent_delta or 0), MAX_TIME_DELTA))
        conn.execute(
            """INSERT INTO attempt_answers (attempt_id, question_id, selected, marked, visited, time_spent, answered_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (attempt_id, question_id) DO UPDATE SET selected = excluded.selected, marked = excluded.marked,
                 visited = excluded.visited, time_spent = excluded.time_spent, answered_at = excluded.answered_at""",
            (attempt_id, question_id, selected, marked, visited or int(selected is not None), spent, _iso(_now())),
        )
    if selected is not None and (current is None or current["selected"] is None):
        _log_activity(questions=1)
    return {"ok": True, "question_id": question_id, "selected": selected, "marked": bool(marked), "visited": bool(visited or selected is not None), "time_spent": spent}


def record_violation(attempt_id: int, kind: str, detail: str | None) -> dict[str, Any]:
    with db.tx() as conn:
        expire_if_needed(conn, attempt_id)
        attempt = _attempt_row(conn, attempt_id)
        limit = _max_violations(conn)
        if attempt["status"] != "in_progress":
            return {"count": attempt["violation_count"], "max": limit, "auto_submitted": attempt["status"] == "auto_submitted"}
        count = attempt["violation_count"] + 1
        conn.execute("INSERT INTO violations (attempt_id, kind, detail, created_at) VALUES (?, ?, ?, ?)", (attempt_id, kind[:60], (detail or "")[:300], _iso(_now())))
        conn.execute("UPDATE attempts SET violation_count = ? WHERE id = ?", (count, attempt_id))
        auto = count >= limit
        if auto:
            _finalize(conn, attempt_id, "auto_submitted", _now())
        return {"count": count, "max": limit, "auto_submitted": auto}


def submit_section(attempt_id: int, section: str) -> dict[str, Any]:
    if section not in SECTIONS:
        raise _fail(404, "Unknown section.")
    with db.tx() as conn:
        expire_if_needed(conn, attempt_id)
        attempt = _attempt_row(conn, attempt_id)
        open_section = _open_section(conn, attempt_id) if attempt["status"] == "in_progress" else None
        if open_section is None or open_section["section"] != section:
            if attempt["status"] != "in_progress" or _section_rows(conn, attempt_id).get(section) is not None:
                # Expired a moment ago or double-clicked: report state instead of failing the user.
                return _submit_state(conn, attempt_id)
            raise _fail(409, f"Section {section} is not open.")
        now = _now()
        if section == "A":
            _score_into_section(conn, attempt, "A", now)
            _start_section(conn, attempt_id, "B", now)
        else:
            _finalize(conn, attempt_id, "submitted", now)
        return _submit_state(conn, attempt_id)


def submit_attempt(attempt_id: int) -> dict[str, Any]:
    with db.tx() as conn:
        expire_if_needed(conn, attempt_id)
        attempt = _attempt_row(conn, attempt_id)
        if attempt["status"] == "in_progress":
            _finalize(conn, attempt_id, "submitted", _now())
        return _submit_state(conn, attempt_id)


def _submit_state(conn: sqlite3.Connection, attempt_id: int) -> dict[str, Any]:
    attempt = _attempt_row(conn, attempt_id)
    section = _open_section(conn, attempt_id) if attempt["status"] == "in_progress" else None
    return {
        "attempt_id": attempt_id, "status": attempt["status"], "finished": attempt["status"] != "in_progress",
        "next_section": section["section"] if section else None, "total_score": attempt["total_score"],
    }


# ---------- results ----------

def get_result(attempt_id: int) -> dict[str, Any]:
    with db.tx() as conn:
        expire_if_needed(conn, attempt_id)
        attempt = _attempt_row(conn, attempt_id)
        if attempt["status"] == "in_progress":
            raise _fail(409, "The attempt is still in progress.")
        if not attempt["result_json"]:
            _finalize(conn, attempt_id, attempt["status"], _now())
            attempt = _attempt_row(conn, attempt_id)
        mock = conn.execute("SELECT title FROM mocks WHERE id = ?", (attempt["mock_id"],)).fetchone()
        result = json.loads(attempt["result_json"])
        # Exam-marked flag is read live so results cached before it existed still carry it.
        marked = {qid: a["marked"] for qid, a in _answers(conn, attempt_id).items()}
        for item in result.get("review", []):
            item["marked"] = bool(marked.get(item["id"]))
        return {
            "attempt_id": attempt_id, "mock_id": attempt["mock_id"], "mock_title": mock["title"] if mock else attempt["mock_id"],
            "status": attempt["status"], "started_at": attempt["started_at"], "submitted_at": attempt["submitted_at"], **result,
        }


def list_attempts() -> list[dict[str, Any]]:
    with db.tx() as conn:
        for row in conn.execute("SELECT id FROM attempts WHERE status = 'in_progress'").fetchall():
            expire_if_needed(conn, row["id"])
        rows = conn.execute(
            "SELECT a.*, m.title AS mock_title, m.day AS mock_day FROM attempts a LEFT JOIN mocks m ON m.id = a.mock_id ORDER BY a.id DESC"
        ).fetchall()
        out = []
        for a in rows:
            secs = {s["section"]: s for s in conn.execute("SELECT * FROM attempt_sections WHERE attempt_id = ?", (a["id"],)).fetchall()}
            out.append({
                "id": a["id"], "mock_id": a["mock_id"], "mock_title": a["mock_title"], "day": a["mock_day"], "status": a["status"],
                "started_at": a["started_at"], "submitted_at": a["submitted_at"], "violation_count": a["violation_count"],
                "total_score": a["total_score"], "total_max": a["total_max"],
                "section_scores": {k: secs[k]["score"] for k in SECTIONS if k in secs and secs[k]["score"] is not None},
            })
        return out
