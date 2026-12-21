"""Core endpoints: profile, syllabus, topics, practice, bookmarks, dashboard, plan, research, reset."""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .. import db
from ..services import content, exam, progress

router = APIRouter()

PROFILE_COLUMNS = ("name", "target_course", "exam_date", "theme", "daily_goal_min", "max_violations")
RESET_TABLES = ("topic_progress", "topic_notes", "quiz_attempts", "bookmarks", "attempts", "plan_progress", "activity_log")
QUIZ_FALLBACK_SIZE = 10
MAX_PRACTICE = 100


class ProfileUpdate(BaseModel):
    name: str | None = Field(None, max_length=80)
    target_course: str | None = Field(None, max_length=80)
    exam_date: str | None = None
    theme: Literal["light", "dark", "system"] | None = None
    daily_goal_min: int | None = Field(None, ge=0, le=1440)
    max_violations: int | None = Field(None, ge=1, le=20)


class StatusBody(BaseModel):
    status: Literal["not_started", "in_progress", "completed"]


class NotesBody(BaseModel):
    text: str = Field(max_length=100_000)


class AnswersBody(BaseModel):
    answers: dict[str, int] = {}


class BookmarkBody(BaseModel):
    question_id: str


class TaskBody(BaseModel):
    done: bool


class ResetBody(BaseModel):
    confirm: str


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _topic_row(conn, topic_id: str):
    row = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "That topic does not exist.")
    return row


def _profile(conn) -> dict[str, Any]:
    row = conn.execute(f"SELECT {', '.join(PROFILE_COLUMNS)}, created_at FROM profile WHERE id = 1").fetchone()
    return dict(row)


@router.get("/api/profile")
def get_profile():
    conn = db.get_conn()
    try:
        return _profile(conn)
    finally:
        conn.close()


@router.put("/api/profile")
def put_profile(body: ProfileUpdate):
    changes = {k: getattr(body, k) for k in body.model_fields_set if k in PROFILE_COLUMNS}
    if "exam_date" in changes and changes["exam_date"] in ("", None):
        changes["exam_date"] = None
    elif "exam_date" in changes:
        try:
            date.fromisoformat(changes["exam_date"])
        except ValueError:
            raise HTTPException(422, "Invalid request: exam_date must look like 2026-12-31.") from None
    for key in ("name", "target_course", "theme", "daily_goal_min", "max_violations"):
        if key in changes and changes[key] is None:
            del changes[key]
    with db.tx() as conn:
        if changes:
            assignments = ", ".join(f"{k} = ?" for k in changes)
            conn.execute(f"UPDATE profile SET {assignments} WHERE id = 1", tuple(changes.values()))
        return _profile(conn)


@router.get("/api/syllabus")
def get_syllabus():
    conn = db.get_conn()
    try:
        taxonomy_sections = {s["id"]: s for s in content.load_taxonomy().get("sections") or [] if isinstance(s, dict) and "id" in s}
        rows = conn.execute(
            """SELECT t.id, t.section, t.group_id, t.title, t.est_minutes,
                      COALESCE(p.status, 'not_started') AS status, p.quiz_best,
                      (SELECT COUNT(*) FROM questions q WHERE q.topic = t.id) AS question_count
               FROM topics t LEFT JOIN topic_progress p ON p.topic_id = t.id ORDER BY t.sort"""
        ).fetchall()
        sections: dict[str, dict[str, Any]] = {}
        for row in rows:
            meta = taxonomy_sections.get(row["section"], {})
            section = sections.setdefault(row["section"], {"id": row["section"], "title": meta.get("title", row["section"]),
                                                           "required": meta.get("required", True), "groups": {}, "total": 0, "completed": 0})
            group = section["groups"].setdefault(row["group_id"], {"id": _slug(row["group_id"]), "title": row["group_id"], "topics": []})
            group["topics"].append({"id": row["id"], "title": row["title"], "status": row["status"], "quiz_best": row["quiz_best"],
                                    "est_minutes": row["est_minutes"], "question_count": row["question_count"]})
            section["total"] += 1
            section["completed"] += 1 if row["status"] == "completed" else 0
        out = []
        for section in sections.values():
            section["groups"] = list(section["groups"].values())
            section["percent"] = round(100 * section["completed"] / section["total"]) if section["total"] else 0
            out.append(section)
        total = sum(s["total"] for s in out)
        completed = sum(s["completed"] for s in out)
        return {"sections": out, "overall": {"total": total, "completed": completed, "percent": round(100 * completed / total) if total else 0},
                "overall_percent": round(100 * completed / total) if total else 0}
    finally:
        conn.close()


def _quiz_questions(conn, topic_id: str, notes: dict[str, Any] | None) -> list[Any]:
    ids = [i for i in (notes or {}).get("quiz_ids") or [] if isinstance(i, str)]
    rows = []
    if ids:
        marks = ",".join("?" * len(ids))
        by_id = {r["id"]: r for r in conn.execute(f"SELECT * FROM questions WHERE id IN ({marks}) AND topic = ?", (*ids, topic_id))}
        rows = [by_id[i] for i in ids if i in by_id]
    if not rows:
        rows = conn.execute("SELECT * FROM questions WHERE topic = ? ORDER BY id LIMIT ?", (topic_id, QUIZ_FALLBACK_SIZE)).fetchall()
    return rows


@router.get("/api/topics/{topic_id}")
def get_topic(topic_id: str):
    with db.tx() as conn:
        topic = _topic_row(conn, topic_id)
        progress.visit_topic(conn, topic_id)
        notes = content.load_notes(topic_id)
        user_notes = conn.execute("SELECT text FROM topic_notes WHERE topic_id = ?", (topic_id,)).fetchone()
        quiz = [content.question_from_row(r) for r in _quiz_questions(conn, topic_id, notes)]
        notes_json = {k: v for k, v in (notes or {}).items() if k != "quiz_ids"}
        return {
            "id": topic["id"], "title": topic["title"], "section": topic["section"], "group": topic["group_id"], "est_minutes": topic["est_minutes"],
            "notes_available": notes is not None,
            **{k: v for k, v in notes_json.items() if k not in ("id", "title", "section", "group", "est_minutes")},
            "notes": notes_json,
            "progress": progress.get_progress(conn, topic_id),
            "notes_text": user_notes["text"] if user_notes else "",
            "quiz": quiz,
        }


@router.post("/api/topics/{topic_id}/progress")
def post_topic_progress(topic_id: str, body: StatusBody):
    with db.tx() as conn:
        _topic_row(conn, topic_id)
        return progress.set_status(conn, topic_id, body.status)


@router.put("/api/topics/{topic_id}/notes")
def put_topic_notes(topic_id: str, body: NotesBody):
    with db.tx() as conn:
        _topic_row(conn, topic_id)
        now = db.now_iso()
        conn.execute("INSERT INTO topic_notes (topic_id, text, updated_at) VALUES (?, ?, ?) ON CONFLICT(topic_id) DO UPDATE SET text = excluded.text, updated_at = excluded.updated_at",
                     (topic_id, body.text, now))
        return {"text": body.text, "updated_at": now}


@router.post("/api/topics/{topic_id}/quiz")
def post_topic_quiz(topic_id: str, body: AnswersBody):
    with db.tx() as conn:
        _topic_row(conn, topic_id)
        questions = _quiz_questions(conn, topic_id, content.load_notes(topic_id))
        if not questions:
            raise HTTPException(404, "This topic has no quiz questions yet.")
        graded = progress.score_answers(conn, [q["id"] for q in questions], body.answers)
        progress.record_quiz(conn, topic_id, graded)
        return {"score": graded["score"], "total": graded["total"], "results": [{k: r[k] for k in ("id", "correct", "answer", "explanation", "selected")} for r in graded["results"]],
                "progress": progress.get_progress(conn, topic_id)}


@router.get("/api/practice")
def get_practice(topic: str | None = None, section: Literal["A", "B", "C"] | None = None, n: int = Query(10, ge=1, le=MAX_PRACTICE),
                 difficulty: Literal["easy", "medium", "hard"] | None = None, high_yield: bool | None = None):
    clauses, args = [], []
    if topic:
        topics = [t for t in topic.split(",") if t]
        clauses.append(f"topic IN ({','.join('?' * len(topics))})")
        args += topics
    for column, value in (("section", section), ("difficulty", difficulty)):
        if value:
            clauses.append(f"{column} = ?")
            args.append(value)
    if high_yield:
        clauses.append("high_yield = 1")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = db.get_conn()
    try:
        rows = conn.execute(f"SELECT * FROM questions {where} ORDER BY RANDOM() LIMIT ?", (*args, n)).fetchall()
        return {"questions": [content.question_from_row(r) for r in rows], "count": len(rows)}
    finally:
        conn.close()


@router.post("/api/practice/check")
def post_practice_check(body: AnswersBody):
    if not body.answers:
        raise HTTPException(422, "Invalid request: answers is empty.")
    with db.tx() as conn:
        if set(body.answers) & exam.locked_question_ids(conn):
            raise HTTPException(409, "Those questions belong to an exam in progress. Finish the exam to see answers.")
        graded = progress.score_answers(conn, list(body.answers), body.answers)
        progress.record_practice(conn, graded)
        return {"score": graded["score"], "total": graded["total"], "results": [{k: r[k] for k in ("id", "correct", "answer", "explanation", "selected")} for r in graded["results"]]}


@router.get("/api/bookmarks")
def get_bookmarks():
    with db.tx() as conn:
        locked = exam.locked_question_ids(conn)
        rows = conn.execute("SELECT q.*, b.created_at AS bookmarked_at FROM bookmarks b JOIN questions q ON q.id = b.question_id ORDER BY b.created_at DESC").fetchall()
        return {"bookmarks": [{**content.question_from_row(r, with_answer=r["id"] not in locked), "bookmarked_at": r["bookmarked_at"]} for r in rows]}


@router.post("/api/bookmarks")
def post_bookmark(body: BookmarkBody):
    with db.tx() as conn:
        if conn.execute("SELECT 1 FROM questions WHERE id = ?", (body.question_id,)).fetchone() is None:
            raise HTTPException(404, "That question does not exist.")
        conn.execute("INSERT OR IGNORE INTO bookmarks (question_id, created_at) VALUES (?, ?)", (body.question_id, db.now_iso()))
        return {"question_id": body.question_id, "bookmarked": True}


@router.delete("/api/bookmarks")
@router.delete("/api/bookmarks/{question_id}")
def delete_bookmark(question_id: str | None = None, qid: str | None = Query(None, alias="question_id")):
    target = question_id or qid
    if not target:
        raise HTTPException(422, "Invalid request: question_id is required.")
    with db.tx() as conn:
        conn.execute("DELETE FROM bookmarks WHERE question_id = ?", (target,))
        return {"question_id": target, "bookmarked": False}


@router.get("/api/dashboard")
def get_dashboard():
    conn = db.get_conn()
    try:
        return progress.dashboard(conn)
    finally:
        conn.close()


@router.get("/api/plan")
def get_plan():
    conn = db.get_conn()
    try:
        days = progress.plan_state(conn)
        return {"days": days, "current_day": progress.current_plan_day(conn), "total_days": progress.PLAN_DAYS}
    finally:
        conn.close()


@router.post("/api/plan/{day}/tasks/{key}")
def post_plan_task(day: int, key: str, body: TaskBody):
    with db.tx() as conn:
        row = conn.execute("SELECT payload_json FROM plan_days WHERE day = ?", (day,)).fetchone()
        if row is None:
            raise HTTPException(404, "That plan day does not exist.")
        keys = {t["key"] for t in content.plan_tasks(json.loads(row["payload_json"]))}
        if key not in keys:
            raise HTTPException(404, "That plan task does not exist.")
        conn.execute(
            "INSERT INTO plan_progress (day, task_key, done, done_at) VALUES (?, ?, ?, ?) ON CONFLICT(day, task_key) DO UPDATE SET done = excluded.done, done_at = excluded.done_at",
            (day, key, 1 if body.done else 0, db.now_iso() if body.done else None),
        )
        return {"day": day, "key": key, "done": body.done}


@router.get("/api/research")
def get_research():
    return content.load_research()


@router.post("/api/data/reset")
def post_reset(body: ResetBody):
    if body.confirm != "RESET":
        raise HTTPException(400, 'Type "RESET" to confirm.')
    with db.tx() as conn:
        for table in RESET_TABLES:
            conn.execute(f"DELETE FROM {table}")
    return {"reset": True}
