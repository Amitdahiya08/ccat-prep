# CCAT Prep

CCAT Prep is a local study platform for the C-DAC Common Admission Test (C-CAT). It has topic notes for the whole syllabus, topic quizzes, a 20-day study plan and 20 timed mock tests that behave like the real computer-based paper: two one-hour sections, +3 for a right answer, -1 for a wrong one, a question palette, and a screen lock.

Everything runs on your computer. No accounts, no cloud, no Docker. Your progress stays in this folder.

## What you need

- A Mac or a Windows PC, and an internet connection for the first start.
- [Git](https://git-scm.com/downloads) to download the project (or download the ZIP and unzip it).
- A modern desktop browser. Chrome or Edge work best for the screen lock.
- That is all. The start script installs Python 3.13 and everything else it needs by itself.

## Start CCAT Prep

### On a Mac

Open the **Terminal** app, go to the folder you downloaded, and run:

```sh
cd ccat-prep
./start.sh
```

### On Windows

Open **PowerShell**, go to the folder you downloaded, and run:

```powershell
cd ccat-prep
.\start.bat
```

Or open the `ccat-prep` folder in File Explorer and double-click **start.bat**.

Next time, run the same command again. CCAT Prep opens in your browser at **http://127.0.0.1:4500**.

## What happens the first time

1. The start script installs **uv**, a small tool that installs Python for you (only if you do not have it yet).
2. uv downloads Python 3.13 and the few packages CCAT Prep needs. This takes a minute or two, once.
3. The app creates its database and loads all the notes, questions, mocks and the plan into it.
4. Your browser opens. Fill in your name, exam date and daily goal on the Profile page (all optional).

Keep the terminal window open while you study; closing it stops the app. Press **Ctrl+C** in it to stop it yourself.

## Where things live

| What | Where |
|---|---|
| Your progress, notes, attempts, results | `data/ccat.db` inside this folder |
| Notes, questions, mocks, plan | `content/` (read by the app on every start) |
| The web pages | `web/` |

To back up your progress, copy `data/ccat.db` while the app is stopped. To start from zero, use Settings, or delete `data/ccat.db`.

## The 20-day flow

Open **Plan** and work through the days in order. Each day gives you topics to study (notes, formulas, shortcuts, traps), a short quiz per topic, and on most days a full mock test. Tick tasks off as you finish; the Dashboard shows your progress, streak, weak topics and the next mock.

The mocks: 100 questions each (50 in Section A, 50 in Section B), 60 minutes per section. The clock runs on the server, so refreshing the page never gives you extra time. Section A must be submitted or time out before Section B starts, and you cannot go back to it. After each mock you get a score, topic accuracy, time per question, and a review with explanations. Analytics shows your trend across mocks.

## How the screen lock works

During a mock the page goes fullscreen and watches for you leaving it: switching tabs, minimising, losing window focus, leaving fullscreen. Each one is recorded as a violation. Copy, paste, right-click and the common developer-tool shortcuts are blocked. When violations reach the limit (3 by default, change it in Settings) the whole attempt is submitted automatically.

It is honest to say this is **best effort**. A web page cannot lock your computer: it cannot stop Alt+Tab, Cmd+Tab or the Windows key, a second monitor, another device, or screenshots. It deters and records; it is not proctoring. Details are in [docs/SCREEN_LOCK.md](docs/SCREEN_LOCK.md).

## About the content

- **The questions are original practice questions.** They are modelled on the question patterns that candidates commonly report for C-CAT. They are not real past papers.
- **C-DAC publishes no past papers.** Only memory-based versions circulate online, so nothing here claims to be an actual C-CAT question, and topic weightage is an estimate from third-party reports, not an official figure.
- **What "repeat rate" means.** From Mock 3 onward each mock brings back 6 to 13 of its 100 questions from earlier mocks (never from the mock just before, and no question appears more than twice). Real papers re-ask stock facts, so this is spaced revision. It is never a claim that C-CAT repeats these exact items.
- **Official facts** (dates, courses, eligibility, fees, ranking, syllabus) come from C-DAC's own pages and the [Feb-2027 Admission Booklet](https://cdac.in/index.aspx?id=acts_photo&dynamicid=PDF/Admission%20Booklet%20V1_0.pdf), retrieved on 2026-12-21. They change every cycle, so confirm on [cdac.in](https://cdac.in/index.aspx?id=acts) before acting. The Research page lists each source and any place where sources disagree.
- **Syllabus followed.** The bank follows the official Feb-2027 syllabus: Section A is English, Quantitative Aptitude, Reasoning and Computer Fundamentals & Concepts of Programming; Section B is C, Data Structures, OOP using C++, Operating Systems & Networking, and Basics of Big Data & AI. There is no DBMS, Java or Python, because none has ever been in the official syllabus. Section C (Category III courses) has notes only, no mocks.
- **How the questions were chosen.** Topics, style and level follow nine real papers from 2017-2019 and candidate reports from 2024-2026; the Research page ("What real papers ask") lists what is included, what was left out and how strong the evidence is.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `CCATPREP_PORT` | `4500` | Port to listen on |
| `CCATPREP_DATA_DIR` | `data/` | Folder holding `ccat.db` |
| `CCATPREP_NO_BROWSER` | unset | Set to `1` to not open the browser |
| `CCATPREP_SECTION_MINUTES` | `60` | Minutes per mock section (set small to test timers) |

Example, on another port:

```sh
CCATPREP_PORT=4501 ./start.sh
```

```powershell
$env:CCATPREP_PORT="4501"; .\start.bat
```

## Troubleshooting

**"Port 4500 is already in use."** Another program, or another CCAT Prep window, uses that port. Close it, or start on another port as shown above.

**"uv was installed, but this terminal cannot find it yet."** Close the terminal, open a new one, and start again.

**The first start is very slow on Windows.** Antivirus scans every new file Python installs. Give it a few minutes; later starts are fast.

**"Running scripts is disabled on this system."** Use `start.bat`, which runs the PowerShell script with the right permission for that one run.

**The mock keeps asking for fullscreen.** Click "Enter fullscreen" on the gate. Some browsers (notably on iPad and iPhone) cannot do fullscreen for web pages; use a desktop browser for mocks.

**A violation was counted when I did nothing.** A notification, a permission prompt or a window that took focus can count. Raise the limit in Settings if that keeps happening.

## For developers

Check the content, the mocks and the whole app end to end (boots a throwaway server on a temp folder, never touches `data/`):

```sh
uv run python scripts/validate_content.py
uv run python scripts/build_mocks.py --check
uv run python scripts/smoke_test.py
```

| Path | What |
|---|---|
| `ccatprep/` | FastAPI server, SQLite, exam engine, scoring |
| `content/topics/`, `content/questions/` | Notes (YAML) and questions (JSON) |
| `content/taxonomy.yaml`, `content/CONTRACT.md` | Syllabus, mock blueprint and the content schema |
| `scripts/validate_content.py` | Schema, duplicate and coverage checks |
| `scripts/build_mocks.py` | Builds `content/mocks/mock_01..20.json` and `report.json` (seeded, repeatable) |
| `scripts/build_plan.py` | Builds `content/plan.yaml` |
| `scripts/scrape_notices.py` | Optional, polite fetch of C-DAC notices |
| `web/` | Plain JavaScript pages, no build step |

## License

See the repository for licence terms.
