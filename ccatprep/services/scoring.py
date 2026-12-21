"""Pure scoring helpers for mock attempts: no I/O, plain dicts in and out."""
from __future__ import annotations

from typing import Any

MARKS_CORRECT = 3
MARKS_WRONG = -1
SECTION_MAX = 150


def grade_question(question: dict[str, Any], answer: dict[str, Any] | None) -> str:
    selected = (answer or {}).get("selected")
    if selected is None:
        return "unattempted"
    return "correct" if selected == question["answer"] else "wrong"


def score_section(questions: list[dict[str, Any]], answers: dict[str, dict[str, Any]], max_marks: int = SECTION_MAX) -> dict[str, Any]:
    correct = wrong = unattempted = 0
    for q in questions:
        verdict = grade_question(q, answers.get(q["id"]))
        if verdict == "correct":
            correct += 1
        elif verdict == "wrong":
            wrong += 1
        else:
            unattempted += 1
    attempted = correct + wrong
    return {
        "score": correct * MARKS_CORRECT + wrong * MARKS_WRONG,
        "max": max_marks,
        "correct": correct,
        "wrong": wrong,
        "unattempted": unattempted,
        "accuracy": round(correct / attempted * 100, 1) if attempted else 0.0,
    }


def topic_breakdown(questions: list[dict[str, Any]], answers: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    for q in questions:
        row = stats.setdefault(q["topic"], {"topic": q["topic"], "section": q["section"], "correct": 0, "wrong": 0, "unattempted": 0, "time_spent": 0})
        answer = answers.get(q["id"])
        row[grade_question(q, answer)] += 1
        row["time_spent"] += int((answer or {}).get("time_spent") or 0)
    out = []
    for row in stats.values():
        total = row["correct"] + row["wrong"] + row["unattempted"]
        attempted = row["correct"] + row["wrong"]
        row["total"] = total
        row["accuracy"] = round(row["correct"] / attempted * 100, 1) if attempted else 0.0
        row["score_pct"] = round(row["correct"] / total * 100, 1) if total else 0.0
        out.append(row)
    return sorted(out, key=lambda r: (r["section"], r["topic"]))


def review_items(questions: list[dict[str, Any]], answers: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    items = []
    for q in questions:
        answer = answers.get(q["id"]) or {}
        verdict = grade_question(q, answer)
        items.append({
            "id": q["id"],
            "section": q["section"],
            "topic": q["topic"],
            "question": q["question"],
            "options": q["options"],
            "selected": answer.get("selected"),
            "answer": q["answer"],
            "explanation": q["explanation"],
            "correct": None if verdict == "unattempted" else verdict == "correct",
            "is_repeat": bool(q.get("is_repeat")),
            "high_yield": bool(q.get("high_yield")),
            "time_spent": int(answer.get("time_spent") or 0),
        })
    return items


def repeat_info(questions: list[dict[str, Any]]) -> dict[str, Any]:
    repeats = [q for q in questions if q.get("is_repeat")]
    earlier: list[str] = []
    for q in repeats:
        for mock_id in q.get("earlier_mocks") or []:
            if mock_id not in earlier:
                earlier.append(mock_id)
    return {
        "count": len(repeats),
        "total": len(questions),
        "pct": round(len(repeats) / len(questions) * 100, 1) if questions else 0.0,
        "earlier_mocks": sorted(earlier),
        "questions": [{"id": q["id"], "section": q["section"], "earlier_mocks": q.get("earlier_mocks") or []} for q in repeats],
    }


def build_result(
    sections: dict[str, dict[str, Any]],
    questions: list[dict[str, Any]],
    answers: dict[str, dict[str, Any]],
    violations: list[dict[str, Any]],
) -> dict[str, Any]:
    """`sections` maps section id to its score_section() dict; questions are in exam order."""
    total = sum(s["score"] for s in sections.values())
    total_max = sum(s["max"] for s in sections.values())
    time_by_section = {sec: 0 for sec in sections}
    for q in questions:
        time_by_section[q["section"]] = time_by_section.get(q["section"], 0) + int((answers.get(q["id"]) or {}).get("time_spent") or 0)
    time_total = sum(time_by_section.values())
    return {
        "scores": sections,
        "total": {"score": total, "max": total_max, "percent": round(total / total_max * 100, 1) if total_max else 0.0},
        "topic_accuracy": topic_breakdown(questions, answers),
        "time": {
            "total_seconds": time_total,
            "by_section": time_by_section,
            "avg_per_question": round(time_total / len(questions), 1) if questions else 0.0,
        },
        "violations": violations,
        "repeat_info": repeat_info(questions),
        "review": review_items(questions, answers),
    }
