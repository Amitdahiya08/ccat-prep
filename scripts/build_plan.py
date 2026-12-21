#!/usr/bin/env python3
"""Write content/plan.yaml: a 20-day plan (Section A + B study each day, a topic quiz after each topic, a mock per day)."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
STUDY_DAYS = 16
DAY_BUDGET_MIN, DAY_CAP_MIN = 250, 270
QUIZ_MIN, REVISION_MIN, MOCK_MIN = 15, 30, 120
REVISION_FROM_DAY, REVISION_WINDOW = 6, 3

# Highest-weight topics first (blueprint: Quant 20, C 9, DS 9, OS 7, DBMS 7), foundations before dependants.
ORDER_A = ("q_percent r_series eng_vocab q_ratio r_coding eng_grammar q_profit r_blood eng_cloze q_tsd r_direction eng_error q_work "
           "r_syllogism eng_idioms q_avg_age r_ranking eng_rc q_numsys r_analogy eng_jumble q_simplify r_classify q_algebra r_seating "
           "q_geom r_statement q_series r_venn q_di r_clock_cal q_stats r_datasuff q_prob q_trig").split()
ORDER_B = ("cf_numsys c_basics ds_complexity cf_basics c_funcs c_arrays_str ds_linear os_intro_proc c_ptr ds_tree db_intro_er os_sched "
           "net_models c_struct ds_sort_search db_relational oop_concepts os_sync_dead net_ip ds_graph db_sql py_basics os_mem oop_cpp "
           "db_norm net_proto ds_hash oop_java cf_office os_file_io db_txn net_phys net_security").split()


def load_topics() -> dict[str, dict]:
    data = yaml.safe_load((CONTENT / "taxonomy.yaml").read_text(encoding="utf-8"))
    return {t["id"]: t for t in data["topics"]}


def ordered(order: list[str], section: str, topics: dict[str, dict]) -> list[str]:
    unknown = [t for t in order if t not in topics or topics[t]["section"] != section]
    if unknown:
        raise SystemExit(f"plan order has ids not in section {section}: {unknown}")
    missing = [t for t, v in topics.items() if v["section"] == section and t not in order]
    return list(order) + missing


def pack_days(queue_a: list[str], queue_b: list[str], topics: dict[str, dict]) -> list[list[str]]:
    days: list[list[str]] = []
    queues = {"A": list(queue_a), "B": list(queue_b)}
    turn = "A"
    while queues["A"] or queues["B"]:
        day: list[str] = []
        load = REVISION_MIN if len(days) + 1 >= REVISION_FROM_DAY else 0
        while queues["A"] or queues["B"]:
            side = turn if queues[turn] else ("B" if turn == "A" else "A")
            tid = queues[side][0]
            cost = topics[tid]["est_minutes"] + QUIZ_MIN
            if day and (load + cost > DAY_CAP_MIN or (load >= DAY_BUDGET_MIN and load + cost > DAY_BUDGET_MIN + 15)):
                break
            queues[side].pop(0)
            day.append(tid)
            load += cost
            turn = "B" if side == "A" else "A"
        days.append(day)
    return days


def theme_of(day_topics: list[str], topics: dict[str, dict]) -> str:
    groups: list[str] = []
    for tid in day_topics:
        if topics[tid]["group"] not in groups:
            groups.append(topics[tid]["group"])
    return " + ".join(groups)


def build() -> dict:
    topics = load_topics()
    study_topics = [t for t, v in topics.items() if v["section"] in ("A", "B")]
    plan_days = pack_days(ordered(ORDER_A, "A", topics), ordered(ORDER_B, "B", topics), topics)
    if len(plan_days) > STUDY_DAYS:
        raise SystemExit(f"study topics need {len(plan_days)} days, budget allows {STUDY_DAYS}")
    while len(plan_days) < STUDY_DAYS:  # spread leftover capacity instead of leaving empty study days
        plan_days.append([])
    days: list[dict] = []
    for n, day_topics in enumerate(plan_days, 1):
        tasks: list[dict] = []
        for tid in day_topics:
            tasks.append({"key": f"study_{tid}", "type": "study", "label": f"Study: {topics[tid]['title']}", "topic_id": tid, "est_minutes": topics[tid]["est_minutes"]})
            tasks.append({"key": f"quiz_{tid}", "type": "practice", "label": f"Topic quiz: {topics[tid]['title']}", "topic_id": tid, "est_minutes": QUIZ_MIN})
        if n >= REVISION_FROM_DAY:
            recent = [t for d in plan_days[max(0, n - 1 - REVISION_WINDOW):n - 1] for t in d]
            if recent:
                tasks.append({"key": "revise", "type": "revision", "label": f"Revise weak areas from days {max(1, n - REVISION_WINDOW)}-{n - 1} (re-attempt missed quiz questions)",
                              "topic_ids": recent, "est_minutes": REVISION_MIN})
        tasks.append({"key": "mock", "type": "mock", "label": f"Take Mock Test {n:02d} (2 hours, exam conditions)", "mock_id": f"mock_{n:02d}", "est_minutes": MOCK_MIN})
        title = day_topics and ", ".join(topics[t]["title"].split(":")[0].split(",")[0] for t in day_topics[:3]) or ""
        days.append({"day": n, "title": f"Day {n}: {title}", "theme": theme_of(day_topics, topics), "tasks": tasks})
    days = [d for d in days if d["tasks"]]
    studied = {t["topic_id"] for d in days for t in d["tasks"] if t["type"] == "study"}
    if studied != set(study_topics):
        raise SystemExit(f"study coverage mismatch: {sorted(set(study_topics) ^ studied)}")
    bonus = [t for t, v in topics.items() if v["section"] == "C"]
    days.extend(final_days(len(days), topics, plan_days, bonus))
    validate(days, topics)
    return {"days": days, "bonus_topics": bonus}


def final_days(done: int, topics: dict[str, dict], plan_days: list[list[str]], bonus: list[str]) -> list[dict]:
    a_topics = [t for d in plan_days for t in d if topics[t]["section"] == "A"]
    b_topics = [t for d in plan_days for t in d if topics[t]["section"] == "B"]
    weak_c = [t for t in b_topics if topics[t]["group"] in ("C Programming", "Data Structures")]
    weak_os = [t for t in b_topics if topics[t]["group"] in ("Operating Systems", "Networking", "DBMS")]
    specs = [
        ("Revision: Section A", "Aptitude revision", [("revision", "Revise all Quant formulas and shortcuts, re-attempt missed Quant and Reasoning questions", [t for t in a_topics if topics[t]["group"] != "English"], 60),
                                                       ("revision", "Revise English: vocabulary, grammar and error-spotting traps", [t for t in a_topics if topics[t]["group"] == "English"], 40),
                                                       ("revision", "Revise Computer Fundamentals and Python basics", [t for t in b_topics if topics[t]["group"] in ("Computer Fundamentals", "Python")], 30)]),
        ("Revision: Section B", "Computer Science revision", [("revision", "Revise C, Data Structures and OOP: output-prediction and pointer questions", weak_c + [t for t in b_topics if topics[t]["group"] == "Object-Oriented Programming"], 60),
                                                              ("revision", "Revise OS, Networking and DBMS: scheduling, subnetting, SQL and normalisation", weak_os, 60)]),
        ("Formula sheet and shortcuts", "Consolidation", [("revision", "Re-read every aptitude formula sheet and shortcut list; write your own one-page summary", [t for t in a_topics if topics[t]["group"] == "Quantitative Aptitude"], 60),
                                                           ("revision", "Skim the high-yield and traps lists of all Section B topics", b_topics, 60)]),
        ("Strategy and light revision", "Exam strategy", [("revision", "Light revision of your weakest five topics only (no new material)", a_topics[:0] + weak_c[:5], 40)]),
    ]
    days = []
    for offset, (title, theme, items) in enumerate(specs, 1):
        n = done + offset
        tasks = [{"key": f"rev{i}", "type": kind, "label": label, "topic_ids": ids, "est_minutes": minutes} for i, (kind, label, ids, minutes) in enumerate(items, 1)]
        if offset == len(specs):
            tasks.append({"key": "strategy", "type": "revision", "label": "Strategy: attempt easy questions first, skip and mark long ones, +3/-1 so guess only when two options are eliminated; keep 5 minutes to review each section", "est_minutes": 20})
            tasks.extend({"key": f"bonus_{t}", "type": "study", "label": f"Optional bonus: {topics[t]['title']}", "topic_id": t, "est_minutes": topics[t]["est_minutes"], "optional": True} for t in bonus)
        tasks.append({"key": "mock", "type": "mock", "label": f"Take Mock Test {n:02d} (2 hours, exam conditions)", "mock_id": f"mock_{n:02d}", "est_minutes": MOCK_MIN})
        days.append({"day": n, "title": f"Day {n}: {title}", "theme": theme, "tasks": tasks})
    return days


def validate(days: list[dict], topics: dict[str, dict]) -> None:
    if [d["day"] for d in days] != list(range(1, 21)):
        raise SystemExit(f"plan must have days 1..20, got {[d['day'] for d in days]}")
    mocks_seen = set()
    for d in days:
        keys = [t["key"] for t in d["tasks"]]
        if len(keys) != len(set(keys)):
            raise SystemExit(f"day {d['day']}: duplicate task keys")
        for t in d["tasks"]:
            for tid in ([t["topic_id"]] if "topic_id" in t else []) + t.get("topic_ids", []):
                if tid not in topics:
                    raise SystemExit(f"day {d['day']}: unknown topic {tid}")
            if t["type"] == "mock":
                mocks_seen.add(t["mock_id"])
    if mocks_seen != {f"mock_{n:02d}" for n in range(1, 21)}:
        raise SystemExit("every day needs its own mock_NN")
    for d in days:
        if d["day"] <= STUDY_DAYS:
            load = sum(t["est_minutes"] for t in d["tasks"] if t["type"] != "mock")
            if not 150 <= load <= 270:
                print(f"WARN day {d['day']}: non-mock load {load} min", file=sys.stderr)


def main() -> int:
    plan = build()
    text = "# Generated by scripts/build_plan.py; edit the script, not this file.\n" + yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=200)
    (CONTENT / "plan.yaml").write_text(text, encoding="utf-8")
    loads = [sum(t["est_minutes"] for t in d["tasks"] if t["type"] != "mock") for d in plan["days"]]
    print(f"wrote plan.yaml: {len(plan['days'])} days, non-mock minutes per day {loads}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
