"""Deterministic generator for the OS topics: simulates schedulers, page replacement, Banker's, disk scheduling.

Writes content/questions/<topic>.gen.json for os_sched, os_sync_dead, os_mem, os_file_io.
Run: uv run python scripts/gen/os_gen.py
"""
from __future__ import annotations

import json
import random
import re
from itertools import permutations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "content" / "questions"
SEED = 20261221
DEDUP_JACCARD = 0.85


def pick(templates, k):
    return templates[k % len(templates)]


def toks(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class Bank:
    """Collects questions for one topic, rejecting near-duplicates and balancing answer positions."""

    def __init__(self, topic: str, rng: random.Random) -> None:
        self.topic, self.rng, self.items, self._tok = topic, rng, [], []

    def fresh(self, question: str) -> bool:
        t = toks(question)
        return all(len(t & o) / len(t | o) < DEDUP_JACCARD for o in self._tok)

    def add(self, question, correct, wrongs, explanation, difficulty, tags, pattern=None, high_yield=False):
        wrongs = [w for i, w in enumerate(wrongs) if w != correct and w not in wrongs[:i]][:3]
        assert len(wrongs) == 3, (self.topic, question, correct, wrongs)
        pos = len(self.items) % 4
        options = wrongs[:pos] + [correct] + wrongs[pos:]
        assert options.index(correct) == pos
        n = 500 + len(self.items)
        item = {"id": f"B-{self.topic}-{n:03d}", "section": "B", "topic": self.topic, "difficulty": difficulty,
                "question": question, "options": options, "answer": pos, "explanation": explanation,
                "high_yield": high_yield, "tags": tags}
        if pattern:
            item["source_pattern"] = pattern
        self.items.append(item)
        self._tok.append(toks(question))

    def write(self) -> None:
        (OUT / f"{self.topic}.gen.json").write_text(
            json.dumps(self.items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fill_numbers(correct: float, wrongs: list[float], step: float, fmt, min_gap: float = 0.0) -> tuple[str, list[str]]:
    # min_gap drops distractors that round to the keyed value at the stated precision.
    cands = [w for w in wrongs if abs(w - correct) > max(1e-9, min_gap * abs(correct))]
    k = 1
    while len(set(round(c, 4) for c in cands)) < 3:
        for sgn in (1, -1):
            v = correct + sgn * step * k
            if v > 0 and all(abs(v - c) > 1e-9 for c in cands) and abs(v - correct) > 1e-9:
                cands.append(v)
        k += 1
    seen, out = set(), []
    for c in cands:
        s = fmt(c)
        if s not in seen and s != fmt(correct):
            seen.add(s)
            out.append(s)
    return fmt(correct), out


# ---------------------------------------------------------------- scheduling

def simulate(procs, algo, quantum=None):
    """procs: list of dict(n, at, bt, pr). Returns (finish, first_run, gantt[(name,start,end)])."""
    rem = {p["n"]: p["bt"] for p in procs}
    finish, first, gantt = {}, {}, []

    def log(name, s, e):
        if gantt and gantt[-1][0] == name and gantt[-1][2] == s:
            gantt[-1] = (name, gantt[-1][1], e)
        else:
            gantt.append((name, s, e))

    order = sorted(procs, key=lambda p: (p["at"], p["n"]))
    if algo in ("FCFS", "SJF", "PRIO"):
        t, left = 0, list(order)
        while left:
            ready = [p for p in left if p["at"] <= t]
            if not ready:
                t = min(p["at"] for p in left)
                continue
            if algo == "FCFS":
                p = min(ready, key=lambda x: (x["at"], x["n"]))
            elif algo == "SJF":
                p = min(ready, key=lambda x: (x["bt"], x["at"], x["n"]))
            else:
                p = min(ready, key=lambda x: (x["pr"], x["at"], x["n"]))
            first[p["n"]] = t
            log(p["n"], t, t + p["bt"])
            t += p["bt"]
            finish[p["n"]] = t
            left.remove(p)
    elif algo == "SRTF":
        t = 0
        while len(finish) < len(procs):
            ready = [p for p in procs if p["at"] <= t and rem[p["n"]] > 0]
            if not ready:
                t += 1
                continue
            p = min(ready, key=lambda x: (rem[x["n"]], x["at"], x["n"]))
            first.setdefault(p["n"], t)
            log(p["n"], t, t + 1)
            rem[p["n"]] -= 1
            t += 1
            if rem[p["n"]] == 0:
                finish[p["n"]] = t
    elif algo == "RR":
        t, queue, idx = 0, [], 0
        while len(finish) < len(procs):
            while idx < len(order) and order[idx]["at"] <= t:
                queue.append(order[idx])
                idx += 1
            if not queue:
                t = order[idx]["at"]
                continue
            p = queue.pop(0)
            run = min(quantum, rem[p["n"]])
            first.setdefault(p["n"], t)
            log(p["n"], t, t + run)
            t += run
            rem[p["n"]] -= run
            while idx < len(order) and order[idx]["at"] <= t:
                queue.append(order[idx])
                idx += 1
            if rem[p["n"]] > 0:
                queue.append(p)
            else:
                finish[p["n"]] = t
    return finish, first, gantt


def metrics(procs, finish, first):
    tat = {p["n"]: finish[p["n"]] - p["at"] for p in procs}
    wt = {p["n"]: tat[p["n"]] - p["bt"] for p in procs}
    rt = {p["n"]: first[p["n"]] - p["at"] for p in procs}
    return tat, wt, rt


def avg(d):
    return sum(d.values()) / len(d)


NAME_SETS = [["P1", "P2", "P3", "P4", "P5"], ["A", "B", "C", "D", "E"], ["J1", "J2", "J3", "J4", "J5"],
             ["T1", "T2", "T3", "T4", "T5"], ["W", "X", "Y", "Z", "V"]]
ALGO_NAME = {"FCFS": "First-Come First-Served", "SJF": "non-preemptive Shortest Job First",
             "SRTF": "Shortest Remaining Time First (preemptive SJF)", "PRIO": "non-preemptive priority scheduling (smaller number = higher priority)",
             "RR": "Round Robin"}
RR_NOTE = " If a process arrives at the instant a quantum expires, it joins the queue ahead of the preempted process."


def describe(procs, with_pr=False):
    parts = []
    for p in procs:
        s = f"{p['n']} (arrival {p['at']}, burst {p['bt']}"
        s += f", priority {p['pr']})" if with_pr else ")"
        parts.append(s)
    return "; ".join(parts)


def gen_procs(rng, names, n, zero_arrival=False, distinct_bursts=False, prio=False):
    while True:
        ats = [0] * n if zero_arrival else sorted(rng.randint(0, 6) for _ in range(n))
        if not zero_arrival:
            ats[0] = 0
        bts = [rng.randint(2, 9) for _ in range(n)]
        if distinct_bursts and len(set(bts)) < n:
            continue
        prs = rng.sample(range(1, 7), n)
        return [{"n": names[i], "at": ats[i], "bt": bts[i], "pr": prs[i]} for i in range(n)]


def sched_bank(rng):
    bank = Bank("os_sched", rng)
    diffs = ["easy", "medium", "medium", "hard", "medium", "easy", "medium", "hard", "medium", "medium"]
    plan = ["fcfs_wt", "sjf_tat", "srtf_wt", "rr_wt", "prio_tat", "rr_finish", "rr_resp", "rr_slices",
            "srtf_last", "fcfs_idle", "sjf_wt", "rr_tat", "srtf_tat", "prio_wt", "fcfs_tat", "rr_wt"]
    plan += ["srtf_wt", "rr_wt", "sjf_tat", "rr_finish"]
    tries = 0
    for kind in plan:
        while True:
            tries += 1
            assert tries < 5000
            names = rng.choice(NAME_SETS)
            n = rng.choice([3, 4, 4, 5])
            algo = {"fcfs": "FCFS", "sjf": "SJF", "srtf": "SRTF", "rr": "RR", "prio": "PRIO"}[kind.split("_")[0]]
            q = rng.choice([2, 3, 4]) if algo == "RR" else None
            zero = kind in ("rr_resp",) or (algo == "RR" and rng.random() < 0.4)
            procs = gen_procs(rng, names, n, zero_arrival=zero, distinct_bursts=algo in ("SJF", "SRTF"),
                              prio=algo == "PRIO")
            if kind == "fcfs_idle":
                procs = [dict(p, at=p["at"] + (4 if i else 0)) for i, p in enumerate(procs)]
                procs[1]["at"] += 3
                procs = sorted(procs, key=lambda x: x["at"])
            fin, first, gantt = simulate(procs, algo, q)
            tat, wt, rt = metrics(procs, fin, first)
            body = describe(procs, with_pr=algo == "PRIO")
            ctx = f"{ALGO_NAME[algo]}" + (f" with time quantum {q}" if q else "")
            gantt_txt = ", ".join(f"{a}[{s}-{e}]" for a, s, e in gantt)
            note = RR_NOTE if algo == "RR" else ""
            expl_tail = f" Gantt chart: {gantt_txt}."
            metric = kind.split("_")[1]
            if metric in ("wt", "tat", "resp"):
                val = {"wt": wt, "tat": tat, "resp": rt}[metric]
                word = {"wt": "average waiting time", "tat": "average turnaround time", "resp": "average response time"}[metric]
                question = (f"Processes (all times in ms): {body}. Using {ctx}, what is the {word}?{note}")
                correct, wrongs = avg(val), []
                for alt in ("FCFS", "SJF", "RR", "PRIO"):
                    if alt == algo:
                        continue
                    f2, s2, _ = simulate(procs, alt, q or 3)
                    t2, w2, r2 = metrics(procs, f2, s2)
                    wrongs.append(avg({"wt": w2, "tat": t2, "resp": r2}[metric]))
                other = {"wt": tat, "tat": wt, "resp": wt}[metric]
                wrongs.append(avg(other))
                c, w = fill_numbers(correct, wrongs, 0.5, lambda x: f"{x:.2f} ms")
                per = ", ".join(f"{k}={val[k]}" for k in val)
                label = {"wt": "waiting = turnaround - burst", "tat": "turnaround = finish - arrival",
                         "resp": "response = first run - arrival"}[metric]
                expl = f"Simulate the schedule.{expl_tail} Using {label}: {per}. Sum = {sum(val.values())}, average = {sum(val.values())}/{n} = {correct:.2f} ms."
            elif kind == "rr_finish":
                target = rng.choice([p["n"] for p in procs])
                question = (f"Processes (all times in ms): {body}. Under {ctx}, at what time does {target} complete?{note}")
                correct = fin[target]
                wrongs = [first[target] + [p for p in procs if p["n"] == target][0]["bt"], sum(p["bt"] for p in procs),
                          correct - 1, correct + 2, fin[target] - [p for p in procs if p["n"] == target][0]["at"]]
                c, w = fill_numbers(correct, wrongs, 1, lambda x: f"{int(x)} ms")
                expl = f"Build the Gantt chart.{expl_tail} {target} finishes at {correct} ms."
            elif kind == "rr_slices":
                question = (f"Processes (all times in ms): {body}. Under {ctx}, how many separate CPU slices appear in the Gantt chart (consecutive runs of the same process with no break count as one slice)?{note}")
                correct = len(gantt)
                wrongs = [n, sum(-(-p["bt"] // q) for p in procs) + 1, correct + 1, correct - 1, correct + 2]
                c, w = fill_numbers(correct, wrongs, 1, lambda x: str(int(x)))
                expl = f"Trace the queue.{expl_tail} Count the slices: {correct}."
            elif kind == "srtf_last":
                question = (f"Processes (all times in ms): {body}. Under {ctx}, which process finishes last, and when?")
                last = max(fin, key=lambda k: (fin[k], k))
                correct = f"{last} at {fin[last]} ms"
                wrongs = [f"{k} at {fin[k]} ms" for k in fin if k != last]
                wrongs += [f"{last} at {fin[last] + 1} ms", f"{last} at {fin[last] - 1} ms"]
                c, w = correct, wrongs
                expl = f"Trace with preemption at every unit of time.{expl_tail} The last completion is {last} at {fin[last]} ms."
            elif kind == "fcfs_idle":
                question = (f"A uniprocessor runs {ctx}. Processes (all times in ms): {body}. The CPU may sit idle when no process has arrived. At what time does the last process finish?")
                last = max(fin.values())
                correct = last
                wrongs = [sum(p["bt"] for p in procs), last - 2, last + 3, max(p["at"] for p in procs)]
                c, w = fill_numbers(correct, wrongs, 1, lambda x: f"{int(x)} ms")
                expl = f"The CPU idles until the next arrival whenever the ready queue is empty.{expl_tail} The last finish time is {last} ms, not just the sum of bursts ({sum(p['bt'] for p in procs)})."
            else:
                raise ValueError(kind)
            if not bank.fresh(question):
                continue
            hy = kind in ("rr_wt", "sjf_tat", "fcfs_wt", "srtf_wt", "rr_tat", "sjf_wt")
            diff = "hard" if algo == "SRTF" or (algo == "RR" and not zero) else ("easy" if algo == "FCFS" and kind != "fcfs_idle" else "medium")
            bank.add(question, c, w, expl, diff, [algo.lower(), kind.split("_")[1]], f"{ALGO_NAME[algo].split(' (')[0]} {kind.split('_')[1]} computation", hy)
            break
    return bank


# ---------------------------------------------------------------- Banker's and sync

def safe_scan(avail, alloc, need):
    """Scan in index order, always picking the first process that can finish; returns sequence or None."""
    work, done, seq = list(avail), set(), []
    while len(done) < len(alloc):
        for i in range(len(alloc)):
            if i not in done and all(need[i][j] <= work[j] for j in range(len(work))):
                work = [work[j] + alloc[i][j] for j in range(len(work))]
                done.add(i)
                seq.append(i)
                break
        else:
            return None
    return seq


def valid_sequence(seq, avail, alloc, need):
    work = list(avail)
    for i in seq:
        if any(need[i][j] > work[j] for j in range(len(work))):
            return False
        work = [work[j] + alloc[i][j] for j in range(len(work))]
    return True


def make_state(rng, n, m, want_safe):
    while True:
        mx = [[rng.randint(1, 5) for _ in range(m)] for _ in range(n)]
        alloc = [[rng.randint(0, mx[i][j]) for j in range(m)] for i in range(n)]
        need = [[mx[i][j] - alloc[i][j] for j in range(m)] for i in range(n)]
        avail = [rng.randint(1, 5) for _ in range(m)]
        if (safe_scan(avail, alloc, need) is not None) == want_safe:
            return mx, alloc, need, avail


def table_txt(rows, names, cols):
    return "; ".join(f"{names[i]}: " + " ".join(str(x) for x in rows[i]) for i in range(len(rows)))


def sync_bank(rng):
    bank = Bank("os_sync_dead", rng)
    res = "ABC"
    pn = lambda i: f"P{i}"
    # need matrix items
    for k in range(2):
        n, m = 4, 3
        mx, alloc, need, avail = make_state(rng, n, m, True)
        i, j = rng.randrange(n), rng.randrange(m)
        mt, at_ = table_txt(mx, [pn(x) for x in range(n)], res), table_txt(alloc, [pn(x) for x in range(n)], res)
        q = pick([f"A system has resource types A, B, C. Maximum demand (A B C) - {mt}. Current allocation - {at_}. What is the remaining need of {pn(i)} for resource {res[j]}?",
                  f"For deadlock avoidance the OS records each process's claim and holdings of three resource types. Claims: {mt}. Holdings: {at_}. How many more units of {res[j]} may {pn(i)} still request?"], k)
        c = need[i][j]
        w = [mx[i][j], alloc[i][j], need[(i + 1) % n][j], need[i][j] + 1, need[i][(j + 1) % m]]
        cc, ww = fill_numbers(c, w, 1, lambda x: str(int(x)))
        if bank.fresh(q):
            bank.add(q, cc, ww, f"Need = Max - Allocation. For {pn(i)}: {mx[i][j]} - {alloc[i][j]} = {c} units of {res[j]}.", "easy", ["bankers", "need-matrix"], "Banker's need matrix", True)
    # safe sequence items
    done = 0
    tries_safe = 0
    while done < 3:
        n, m = rng.choice([4, 5]), 3
        mx, alloc, need, avail = make_state(rng, n, m, True)
        seq = safe_scan(avail, alloc, need)
        names = [pn(x) for x in range(n)]
        al_t, nd_t, av_t = table_txt(alloc, names, res), table_txt(need, names, res), ' '.join(map(str, avail))
        q = pick([f"Banker's algorithm with {n} processes and resources A, B, C. Allocation (A B C) - {al_t}. Remaining need - {nd_t}. Available = {av_t}. Which of these is a safe sequence?",
                  f"The OS tracks {n} processes over resource types A, B, C and has {av_t} units free. Units held: {al_t}. Units still needed: {nd_t}. Pick the completion order that keeps the system safe.",
                  f"Given free vector {av_t}, held units {al_t} and outstanding needs {nd_t} for {n} processes, exactly one order below lets every process finish. Which one?"], done + tries_safe)
        tries_safe += 1
        good = " -> ".join(names[i] for i in seq)
        bad = []
        for perm in permutations(range(n)):
            if not valid_sequence(perm, avail, alloc, need):
                bad.append(" -> ".join(names[i] for i in perm))
        if len(bad) < 3 or not bank.fresh(q):
            continue
        bad = rng.sample(bad, 3)
        steps, work = [], list(avail)
        for i in seq:
            work = [work[j] + alloc[i][j] for j in range(m)]
            steps.append(f"{names[i]} finishes, Work = {' '.join(map(str, work))}")
        bank.add(q, good, bad, "Start with Work = Available and repeatedly pick a process whose need fits in Work. " + "; ".join(steps) + f". So {good} is safe; each other listed order starts with, or reaches, a process whose need exceeds Work.", "hard" if n == 5 else "medium", ["bankers", "safe-sequence"], "Banker's safe sequence", True)
        done += 1
    # request grant items
    outcomes = ["grant", "exceeds_avail", "unsafe", "exceeds_need"]
    msgs = {"grant": "Yes - the request can be granted and the state stays safe",
            "exceeds_avail": "No - the request exceeds Available, so the process must wait",
            "unsafe": "No - granting it would leave the system in an unsafe state",
            "exceeds_need": "No - the request exceeds the process's declared remaining need"}
    for want in outcomes:
        while True:
            n, m = 4, 3
            mx, alloc, need, avail = make_state(rng, n, m, True)
            i = rng.randrange(n)
            req = [rng.randint(0, 3) for _ in range(m)]
            if sum(req) == 0:
                continue
            if any(req[j] > need[i][j] for j in range(m)):
                out = "exceeds_need"
            elif any(req[j] > avail[j] for j in range(m)):
                out = "exceeds_avail"
            else:
                a2 = [avail[j] - req[j] for j in range(m)]
                al2 = [row[:] for row in alloc]
                nd2 = [row[:] for row in need]
                for j in range(m):
                    al2[i][j] += req[j]
                    nd2[i][j] -= req[j]
                out = "grant" if safe_scan(a2, al2, nd2) is not None else "unsafe"
            if out != want:
                continue
            names = [pn(x) for x in range(n)]
            al_t, nd_t, av_t, rq_t = table_txt(alloc, names, res), table_txt(need, names, res), ' '.join(map(str, avail)), ' '.join(map(str, req))
            q = pick([f"In a Banker's-algorithm system with resources A, B, C: Allocation - {al_t}. Need - {nd_t}. Available = {av_t}. {names[i]} requests {rq_t}. Should the request be granted immediately?",
                      f"{names[i]} asks for {rq_t} more units of A, B, C. Current holdings: {al_t}; remaining needs: {nd_t}; free units: {av_t}. What does the Banker's algorithm decide?",
                      f"Free pool is {av_t}. Holdings are {al_t} and future needs are {nd_t}. If {names[i]} submits the request vector {rq_t}, the correct response of the avoidance scheme is",
                      f"A request vector of {rq_t} arrives from {names[i]}. The state is: held {al_t}; needed {nd_t}; available {av_t}. Which statement is correct?"], outcomes.index(want))
            if not bank.fresh(q):
                continue
            expl = {"grant": "Request <= Need and <= Available, and after the trial allocation a safe sequence still exists, so grant it.",
                    "exceeds_avail": "Request <= Need but some component is larger than Available, so the process must wait.",
                    "unsafe": "Request <= Need and <= Available, but after the trial allocation no safe sequence exists, so it is rolled back and the process waits.",
                    "exceeds_need": "A request above the remaining need breaks the declared maximum, so it is an error, not a wait."}[want]
            bank.add(q, msgs[want], [v for k, v in msgs.items() if k != want], f"Check Request <= Need, then Request <= Available, then the trial-allocation safety test. {expl}", "hard" if want in ("unsafe", "grant") else "medium", ["bankers", "resource-request"], "Banker's resource request", want in ("grant", "unsafe"))
            break
    # deadlock-free resource counts
    for _ in range(100):
        n, mneed = rng.randint(3, 6), rng.randint(3, 5)
        q = f"{n} processes each need at most {mneed} units of an identical resource type. What is the minimum number of units that guarantees the system is deadlock free?"
        if not bank.fresh(q):
            continue
        r = n * (mneed - 1) + 1
        c, w = fill_numbers(r, [n * mneed, n * (mneed - 1), r + n, r - 2], 1, lambda x: str(int(x)))
        bank.add(q, c, w, f"Worst case every process holds {mneed - 1} units and waits for one more: {n} x {mneed - 1} = {n * (mneed - 1)} units held. One extra unit lets someone finish, so {n * (mneed - 1)} + 1 = {r}.", "medium", ["deadlock", "resource-count"], "minimum resources for deadlock freedom", True)
        break
    for _ in range(100):
        r, mneed = rng.randint(9, 14), rng.randint(3, 4)
        q = f"A system has {r} identical tape drives, and each process may ask for up to {mneed}. What is the largest number of processes that can run without any possibility of deadlock?"
        if not bank.fresh(q):
            continue
        nmax = (r - 1) // (mneed - 1)
        c, w = fill_numbers(nmax, [r // mneed, r // (mneed - 1), nmax + 1, nmax - 1], 1, lambda x: str(int(x)))
        bank.add(q, c, w, f"Deadlock freedom needs R >= n(m-1)+1, i.e. n <= (R-1)/(m-1) = {r - 1}/{mneed - 1}, so n = {nmax}. Using R/m ({r // mneed}) ignores that an unfinished process may hold m-1 units.", "hard", ["deadlock", "resource-count"], "maximum processes for deadlock freedom")
        break
    # semaphore value
    for form in range(2):
        for _ in range(100):
            s0, p, v = rng.randint(2, 8), rng.randint(5, 14), rng.randint(1, 8)
            fin = s0 - p + v
            if form == 0:
                q = f"A counting semaphore starts at {s0}. Then {p} wait (P) operations and {v} signal (V) operations are completed in some interleaving. What is its final value?"
                c, w = fill_numbers(fin, [s0 + p - v, s0 - p, p - v, fin + 2], 1, lambda x: str(int(x)))
                if fin > 0:
                    continue
                expl = f"Each P decrements and each V increments: {s0} - {p} + {v} = {fin}. A negative value -k means k processes are blocked."
            else:
                q = f"Semaphore S is initialised to {s0}. {p} processes execute wait(S) once each and {v} signal operation(s) are issued; no process executes anything else. How many processes remain blocked on S at the end?"
                if p - v - s0 <= 0:
                    continue
                blocked = p - v - s0
                c, w = fill_numbers(blocked, [p - v, p - s0, blocked + 1, blocked - 1 if blocked > 1 else blocked + 3], 1, lambda x: str(int(x)))
                expl = f"Final value = {s0} - {p} + {v} = {s0 - p + v}; its magnitude is the number of waiters: {blocked}. Counting P - V alone ignores the initial permits."
            if not bank.fresh(q):
                continue
            bank.add(q, c, w, expl, "medium", ["semaphore"], "semaphore counting", form == 1)
            break
    return bank


# ---------------------------------------------------------------- memory

def page_faults(refs, frames, algo):
    mem, faults, trace = [], 0, []
    for idx, p in enumerate(refs):
        if p in mem:
            if algo == "LRU":
                mem.remove(p)
                mem.append(p)
            trace.append("H")
            continue
        faults += 1
        trace.append("F")
        if len(mem) == frames:
            if algo in ("FIFO", "LRU"):
                mem.pop(0)
            else:
                future = refs[idx + 1:]
                victim = max(mem, key=lambda x: future.index(x) if x in future else 10**6 + mem.index(x) * -1)
                mem.remove(victim)
        mem.append(p)
    return faults, "".join(trace)


def mem_bank(rng):
    bank = Bank("os_mem", rng)
    # page replacement
    kinds = [("FIFO", 3), ("FIFO", 4), ("LRU", 3), ("LRU", 4), ("OPT", 3), ("OPT", 3), ("FIFO", 3), ("LRU", 3), ("OPT", 4)]
    ask_hits = {6, 7}
    for qi, (algo, frames) in enumerate(kinds):
        while True:
            ln = rng.randint(12, 16)
            refs = [rng.randint(0, 6) for _ in range(ln)]
            f = {a: page_faults(refs, frames, a)[0] for a in ("FIFO", "LRU", "OPT")}
            if len(set(f.values())) < 3 and qi not in (0, 1):
                continue
            rs = " ".join(map(str, refs))
            name = {"FIFO": "FIFO", "LRU": "LRU (least recently used)", "OPT": "the optimal (Belady/OPT)"}[algo]
            if qi in ask_hits:
                hits = ln - f[algo]
                q = pick([f"Starting with {frames} empty frames, the page reference string {rs} is processed using {name} replacement. How many page hits occur?",
                          f"With {frames} frames, initially empty, and {name} replacement, how many references in the string {rs} find their page already in memory?"], qi)
                c, w = fill_numbers(hits, [f[algo], ln - f["FIFO"], ln - f["OPT"], hits + 1, hits - 1], 1, lambda x: str(int(x)))
                expl = f"Trace ({algo}, {frames} frames) gives H/F pattern {page_faults(refs, frames, algo)[1]}; faults = {f[algo]}, so hits = {ln} - {f[algo]} = {hits}."
            else:
                q = pick([f"Consider the reference string {rs} with {frames} initially empty frames. How many page faults occur under {name} replacement?",
                          f"A process with {frames} page frames (all empty at the start) references pages in this order: {rs}. Counting every miss, how many faults does {name} paging produce?",
                          f"Using {name} page replacement and a memory of {frames} frames that begins empty, find the total number of page faults for the sequence {rs}.",
                          f"How often must a pager fetch from disk when the string {rs} runs in {frames} blank frames managed by {name} replacement?",
                          f"The paging trace {rs} is served by {frames} frames, all free at time zero. Which fault count results if victims are chosen by {name} policy?",
                          f"Run the trace {rs} through a {frames}-frame cache of pages under {name} eviction, assuming it starts empty, and report the miss count.",
                          f"Page faults, in total, for reference sequence {rs}: frames available = {frames} (empty initially), replacement rule = {name}."], qi)
                c, w = fill_numbers(f[algo], [f["FIFO"], f["LRU"], f["OPT"], f[algo] + 1, f[algo] - 1], 1, lambda x: str(int(x)))
                expl = f"Simulate hit(H)/fault(F) per reference: {page_faults(refs, frames, algo)[1]}. Faults = {f[algo]}. For comparison FIFO {f['FIFO']}, LRU {f['LRU']}, OPT {f['OPT']}."
            if not bank.fresh(q):
                continue
            bank.add(q, c, w, expl, "medium" if frames == 3 else "hard", ["page-replacement", algo.lower()], f"{algo} page fault count", True)
            break
    # address translation
    for tk in range(3):
        while True:
            pbits = rng.choice([10, 11, 12])
            ps = 2 ** pbits
            table = {pg: rng.randint(2, 12) for pg in range(4)}
            if len(set(table.values())) < 4:
                continue
            page = rng.randrange(4)
            off = rng.randrange(ps)
            la = page * ps + off
            pa = table[page] * ps + off
            tb = f"{table[0]}, {table[1]}, {table[2]}, {table[3]}"
            q = pick([f"Page size is {ps} bytes. The page table maps pages 0, 1, 2, 3 to frames {tb} respectively. What physical address does logical address {la} map to?",
                      f"In a paging system with {ps}-byte frames, a process's pages 0 to 3 sit in frames {tb} (in that order). Translate byte address {la} of the process into the physical byte address.",
                      f"Logical address {la} is issued by a process whose first four pages are held in frames {tb}. If each page holds {ps} bytes, which physical address is accessed?"], tk)
            c, w = fill_numbers(pa, [table[(page + 1) % 4] * ps + off, page * ps + table[page], table[page] * ps + off + ps, la], ps // 8 or 1, lambda x: str(int(x)))
            if not bank.fresh(q):
                continue
            bank.add(q, c, w, f"Page = {la} div {ps} = {page}, offset = {la} mod {ps} = {off}. Frame {table[page]} gives {table[page]} x {ps} + {off} = {pa}.", "medium", ["paging", "address-translation"], "logical to physical address", False)
            break
    # bits and table sizes
    shapes = [(32, 12), (36, 12), (40, 13), (30, 11)]
    for sk, (la_bits, pbits) in enumerate(shapes[:3]):
        q = pick([f"A machine has {la_bits}-bit logical addresses and a page size of {2 ** pbits // 1024} KB. How many entries does a single-level page table need?",
                  f"With a {2 ** pbits // 1024} KB page and {la_bits}-bit virtual addresses, the number of virtual pages, and hence page-table entries, is",
                  f"Virtual addresses are {la_bits} bits wide and pages are {2 ** pbits // 1024} KB each. Counting one entry per page, how large is a flat page table (in entries)?"], sk)
        if not bank.fresh(q):
            continue
        e = 2 ** (la_bits - pbits)
        c, w = f"2^{la_bits - pbits}", [f"2^{la_bits - pbits + 1}", f"2^{la_bits - pbits - 1}", f"2^{pbits}"]
        bank.add(q, c, w, f"Offset bits = log2({2 ** pbits}) = {pbits}; page-number bits = {la_bits} - {pbits} = {la_bits - pbits}; entries = 2^{la_bits - pbits} = {e}.", "easy", ["paging", "page-table"], "page table entry count", False)
    # TLB effective access time
    for tk in range(3):
        while True:
            tlb, mem = rng.choice([10, 20, 5]), rng.choice([80, 100, 120, 200])
            h = rng.choice([0.7, 0.8, 0.9, 0.95])
            eat = h * (tlb + mem) + (1 - h) * (tlb + 2 * mem)
            q = pick([f"TLB lookup takes {tlb} ns and a memory access takes {mem} ns. With a single-level page table and a TLB hit ratio of {int(h * 100)}%, what is the effective memory access time?",
                      f"A paged system probes its TLB in {tlb} ns; main memory needs {mem} ns per access. {int(h * 100)}% of translations hit in the TLB and the page table has one level. Find the average time to fetch one data word.",
                      f"For a one-level page table, main-memory time {mem} ns, associative-cache time {tlb} ns and hit rate {h}, compute the mean time per memory reference."], tk)
            wrongs = [h * mem + (1 - h) * 2 * mem, h * (tlb + mem) + (1 - h) * (2 * mem), (tlb + mem) * 1.0 + 0, eat + mem * 0.1]
            c, w = fill_numbers(eat, wrongs, 5, lambda x: f"{x:g} ns")
            if not bank.fresh(q):
                continue
            bank.add(q, c, w, f"EAT = h(t + m) + (1-h)(t + 2m) = {h}({tlb}+{mem}) + {round(1 - h, 2)}({tlb}+{2 * mem}) = {eat:g} ns. A miss costs the TLB probe plus two memory accesses (table, then data).", "medium", ["tlb", "eat"], "TLB effective access time", True)
            break
    # demand paging EAT
    for dk in range(2):
        while True:
            mem = rng.choice([100, 200])
            svc_ms = rng.choice([5, 8, 10])
            pf = rng.choice([0.0001, 0.0002, 0.001])
            eat = (1 - pf) * mem + pf * svc_ms * 1_000_000
            q = pick([f"Memory access takes {mem} ns and servicing a page fault takes {svc_ms} ms. If the page-fault rate is {pf}, what is the effective access time in ns?",
                      f"Under demand paging, one in every {int(round(1 / pf))} references faults; a fault is handled in {svc_ms} ms while a normal reference costs {mem} ns. The expected time per reference is"], dk)
            wrongs = [mem + pf * svc_ms * 1_000_000, pf * svc_ms * 1_000_000, (1 - pf) * svc_ms * 1_000_000 + pf * mem, eat * 2]
            c, w = fill_numbers(eat, wrongs, 100, lambda x: f"{x:.2f}".rstrip("0").rstrip(".") + " ns", min_gap=0.01)
            if not bank.fresh(q):
                continue
            bank.add(q, c, w, f"Convert {svc_ms} ms = {svc_ms * 1_000_000} ns. EAT = (1-p)m + p x service = {1 - pf:g} x {mem} + {pf} x {svc_ms * 1_000_000} = {eat:g} ns.", "hard", ["demand-paging", "eat"], "demand paging effective access time", False)
            break
    # internal fragmentation
    for fk in range(2):
        while True:
            ps = rng.choice([2048, 4096, 1024])
            size = rng.randint(5000, 30000)
            if size % ps == 0:
                continue
            waste = ps - size % ps
            q = pick([f"A process of {size} bytes is loaded into a paged system with {ps}-byte pages. How many bytes of internal fragmentation result?",
                      f"Memory is divided into {ps}-byte frames. Loading a {size}-byte program leaves how many bytes unused inside its final frame?"], fk)
            c, w = fill_numbers(waste, [size % ps, ps, ps - waste, waste + 100], 64, lambda x: str(int(x)))
            if not bank.fresh(q):
                continue
            pages = -(-size // ps)
            bank.add(q, c, w, f"Pages needed = ceil({size}/{ps}) = {pages}; allocated {pages * ps}; wasted = {pages * ps} - {size} = {waste}. The unused tail of the last page is the internal fragmentation ({size % ps} is only the used part).", "easy", ["fragmentation", "paging"], "internal fragmentation in paging", False)
            break
    # contiguous placement
    for strat in ("first", "best", "worst"):
        while True:
            holes = [rng.choice([100, 200, 300, 500, 600, 150, 250]) for _ in range(5)]
            reqs = rng.sample([90, 120, 180, 210, 280, 400, 450], 3)
            sim = holes[:]
            placed = []
            for r in reqs:
                cand = [i for i, h in enumerate(sim) if h >= r]
                if not cand:
                    placed.append(None)
                    continue
                if strat == "first":
                    k = cand[0]
                elif strat == "best":
                    k = min(cand, key=lambda i: (sim[i], i))
                else:
                    k = max(cand, key=lambda i: (sim[i], -i))
                placed.append(k)
                sim[k] -= r
            if None in placed or len(set(placed)) < 3:
                continue
            sname = {"first": "first-fit", "best": "best-fit", "worst": "worst-fit"}[strat]
            q = (f"Free holes in memory, in address order, are {', '.join(f'{h} KB' for h in holes)}. Requests of {reqs[0]} KB, {reqs[1]} KB and {reqs[2]} KB arrive in that order and are placed using {sname} (a hole keeps its remainder). What is the size of the hole, before allocation, that serves the {reqs[2]} KB request?")
            alt = []
            for s2 in ("first", "best", "worst"):
                if s2 == strat:
                    continue
                sm = holes[:]
                for r in reqs:
                    cd = [i for i, h in enumerate(sm) if h >= r]
                    if not cd:
                        break
                    k = cd[0] if s2 == "first" else (min(cd, key=lambda i: (sm[i], i)) if s2 == "best" else max(cd, key=lambda i: (sm[i], -i)))
                    if r == reqs[2]:
                        alt.append(sm[k])
                    sm[k] -= r
            correct = None
            sm = holes[:]
            trace = []
            for r, k in zip(reqs, placed):
                if r == reqs[2]:
                    correct = sm[k]
                trace.append(f"{r} KB -> hole {k + 1} ({sm[k]} KB), left {sm[k] - r}")
                sm[k] -= r
            c, w = fill_numbers(correct, alt + sorted(set(holes) - {correct}), 50, lambda x: f"{int(x)} KB")
            if not bank.fresh(q):
                continue
            bank.add(q, c, w, f"{sname} trace: " + "; ".join(trace) + f". The last request is served by a {correct} KB hole.", "hard", ["allocation", sname], "first/best/worst fit placement", False)
            break
    return bank


# ---------------------------------------------------------------- file systems / disk

def disk_cost(start, reqs, algo, maxcyl, up=True):
    pos, total, order = start, 0, []
    pending = sorted(reqs)
    if algo == "FCFS":
        for r in reqs:
            total += abs(pos - r)
            pos = r
            order.append(r)
    elif algo == "SSTF":
        rest = list(reqs)
        while rest:
            r = min(rest, key=lambda x: (abs(x - pos), x))
            total += abs(pos - r)
            pos = r
            order.append(r)
            rest.remove(r)
    else:
        hi = [r for r in pending if r >= start]
        lo = [r for r in pending if r < start][::-1]
        if algo == "SCAN":
            seq = hi + [maxcyl] + lo
        elif algo == "LOOK":
            seq = hi + lo
        elif algo == "CSCAN":
            low_part = [r for r in pending if r < start]
            seq = hi + ([maxcyl, 0] if low_part else []) + low_part
        for r in seq:
            total += abs(pos - r)
            pos = r
            order.append(r)
    return total, order


def fmt_size(b: int) -> str:
    for unit, div in (("GB", 2 ** 30), ("MB", 2 ** 20), ("KB", 2 ** 10)):
        if b >= div and b % div == 0:
            return f"{b // div} {unit}"
    return f"{b} B"


def file_bank(rng):
    bank = Bank("os_file_io", rng)
    plan = ["FCFS", "SSTF", "SCAN", "CSCAN", "LOOK", "FCFS", "SSTF", "SCAN"]
    for pk, algo in enumerate(plan):
        while True:
            maxcyl = rng.choice([199, 99, 255])
            start = rng.randint(30, maxcyl - 30)
            reqs = rng.sample(range(0, maxcyl), 6)
            if min(reqs) < 5 or max(reqs) > maxcyl - 5 or not any(r < start for r in reqs) or not any(r > start for r in reqs):
                continue
            tot = {a: disk_cost(start, reqs, a, maxcyl)[0] for a in ("FCFS", "SSTF", "SCAN", "CSCAN", "LOOK")}
            if algo == "SSTF" and any(abs(r - start) == abs(s - start) for r in reqs for s in reqs if r != s):
                continue
            if algo == "SSTF" and len(set(abs(a - b) for a in reqs + [start] for b in reqs + [start] if a != b)) < 10:
                continue
            nm = {"FCFS": "FCFS", "SSTF": "SSTF (shortest seek time first)", "SCAN": "SCAN (elevator, moving towards higher cylinders first and going to the last cylinder before reversing)",
                  "CSCAN": "C-SCAN (moving towards higher cylinders, sweeping to the last cylinder, then jumping back to cylinder 0 and continuing upward; the return jump counts as head movement)",
                  "LOOK": "LOOK (moving towards higher cylinders first, reversing at the last request instead of the disk end)"}[algo]
            rl = ', '.join(map(str, reqs))
            q = pick([f"A disk has cylinders 0 to {maxcyl}. The head is at cylinder {start} and the pending requests are {rl}. What is the total head movement under {nm}?",
                      f"Cylinder requests queued: {rl}. The arm currently rests on cylinder {start} of a drive numbered 0 to {maxcyl}. Using {nm}, how many cylinders does the arm cross in total?"], pk // 5)
            c, w = fill_numbers(tot[algo], [tot[a] for a in tot if a != algo], 5, lambda x: str(int(x)))
            if not bank.fresh(q):
                continue
            order = disk_cost(start, reqs, algo, maxcyl)[1]
            hops, pos = [], start
            for r in order:
                hops.append(f"{pos}->{r} ({abs(pos - r)})")
                pos = r
            bank.add(q, c, w, "Service order and distances: " + ", ".join(hops) + f". Total = {tot[algo]}. For comparison: " + ", ".join(f"{a} {tot[a]}" for a in tot if a != algo) + ".", "easy" if algo == "FCFS" else "medium", ["disk-scheduling", algo.lower()], f"{algo} seek total", pk < 3)
            break
    # inode max file size
    for _ in range(2):
        while True:
            blk = rng.choice([1024, 2048, 4096])
            ptr = rng.choice([4, 8])
            direct = rng.choice([10, 12])
            per = blk // ptr
            tot = (direct + per + per ** 2 + per ** 3) * blk
            ik = len(bank.items)
            q = pick([f"A Unix-style inode has {direct} direct pointers plus one single, one double and one triple indirect pointer. Block size is {blk} bytes and a block pointer is {ptr} bytes. What is the maximum file size addressable (ignore other limits)?",
                      f"A file system uses {blk}-byte blocks and {ptr}-byte disk addresses. Each inode stores {direct} direct addresses and single, double and triple indirect addresses. Largest possible file?"], ik)
            wrongs = [(direct + per + per ** 2) * blk, (direct + per) * blk, (direct + per ** 3) * blk, direct * blk]
            opts = [fmt_size(v) if False else f"{v / 2 ** 30:.2f} GB" if v >= 2 ** 30 else f"{v / 2 ** 20:.2f} MB" for v in [tot] + wrongs]
            if len(set(opts)) < 4 or not bank.fresh(q):
                continue
            expl = f"Pointers per block = {blk}/{ptr} = {per}. Blocks addressed = {direct} + {per} + {per}^2 + {per}^3 = {direct + per + per ** 2 + per ** 3}. Multiply by {blk} bytes = {tot} bytes = {opts[0]}. Leaving out the triple level is the common slip."
            bank.add(q, opts[0], opts[1:], expl, "hard", ["inode", "file-size"], "inode maximum file size", False)
            break
    # RAID capacities
    for lvl in ("5", "1", "0", "6"):
        n = rng.choice([4, 5, 6, 8]) if lvl != "1" else rng.choice([4, 6, 8])
        sz = rng.choice([1, 2, 4])
        usable = {"0": n, "1": n // 2, "5": n - 1, "6": n - 2}[lvl] * sz
        q = f"A RAID {lvl} array is built from {n} identical {sz} TB disks. What is its usable capacity?"
        if not bank.fresh(q):
            continue
        alts = [n * sz, (n - 1) * sz, (n // 2) * sz, (n - 2) * sz, sz]
        c, w = fill_numbers(usable, alts, sz, lambda x: f"{int(x)} TB")
        why = {"0": "striping only, no redundancy: all disks usable", "1": "mirroring halves the raw capacity", "5": "one disk's worth of space holds distributed parity", "6": "two disks' worth of space holds dual parity"}[lvl]
        bank.add(q, c, w, f"RAID {lvl}: {why}. Usable = {usable} TB out of {n * sz} TB raw.", "easy" if lvl in ("0", "1") else "medium", ["raid"], "RAID usable capacity", lvl in ("5", "1"))
    # contiguous file blocks
    for _ in range(1):
        fsz = rng.randint(21, 90) * 1000
        blk = rng.choice([512, 1024, 4096])
        nb = -(-fsz // blk)
        q = f"Files are stored in whole {blk}-byte blocks. How many blocks does a {fsz}-byte file occupy, and how many bytes are wasted in its last block?"
        c = f"{nb} blocks, {nb * blk - fsz} bytes wasted"
        w = [f"{nb - 1} blocks, {fsz - (nb - 1) * blk} bytes wasted", f"{nb + 1} blocks, {(nb + 1) * blk - fsz} bytes wasted", f"{nb} blocks, {fsz % blk} bytes wasted"]
        if bank.fresh(q) and nb * blk - fsz != fsz % blk and len({c, *w}) == 4:
            bank.add(q, c, w, f"ceil({fsz}/{blk}) = {nb} blocks = {nb * blk} bytes; waste = {nb * blk} - {fsz} = {nb * blk - fsz}.", "easy", ["allocation", "fragmentation"], "file blocks and slack space", False)
    return bank


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    for fn in (sched_bank, sync_bank, mem_bank, file_bank):
        bank = fn(random.Random(rng.random()))
        bank.write()
        print(bank.topic, len(bank.items))
    (OUT / "os_intro_proc.gen.json").write_text("[]\n", encoding="utf-8")


if __name__ == "__main__":
    main()
