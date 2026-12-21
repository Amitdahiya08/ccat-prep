CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL DEFAULT '',
    target_course TEXT NOT NULL DEFAULT 'PG-DAC',
    exam_date TEXT,
    theme TEXT NOT NULL DEFAULT 'light',
    daily_goal_min INTEGER NOT NULL DEFAULT 120,
    max_violations INTEGER NOT NULL DEFAULT 3,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS topics (
    id TEXT PRIMARY KEY,
    section TEXT NOT NULL,
    group_id TEXT NOT NULL,
    title TEXT NOT NULL,
    est_minutes INTEGER NOT NULL DEFAULT 0,
    sort INTEGER NOT NULL DEFAULT 0,
    checksum TEXT
);

CREATE TABLE IF NOT EXISTS topic_progress (
    topic_id TEXT PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'completed')),
    quiz_best INTEGER,
    quiz_attempts INTEGER NOT NULL DEFAULT 0,
    last_visited TEXT,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS topic_notes (
    topic_id TEXT PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE,
    text TEXT NOT NULL DEFAULT '',
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    section TEXT NOT NULL,
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL DEFAULT 'medium',
    question TEXT NOT NULL,
    options_json TEXT NOT NULL,
    answer INTEGER NOT NULL CHECK (answer BETWEEN 0 AND 3),
    explanation TEXT NOT NULL DEFAULT '',
    high_yield INTEGER NOT NULL DEFAULT 0,
    tags_json TEXT NOT NULL DEFAULT '[]',
    checksum TEXT
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id TEXT NOT NULL,
    score INTEGER NOT NULL,
    total INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookmarks (
    question_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mocks (
    id TEXT PRIMARY KEY,
    day INTEGER NOT NULL,
    title TEXT NOT NULL,
    repeat_count INTEGER NOT NULL DEFAULT 0,
    repeat_pct REAL NOT NULL DEFAULT 0,
    stats_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS mock_questions (
    mock_id TEXT NOT NULL REFERENCES mocks(id) ON DELETE CASCADE,
    section TEXT NOT NULL CHECK (section IN ('A', 'B')),
    position INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    is_repeat INTEGER NOT NULL DEFAULT 0,
    repeat_of TEXT,
    PRIMARY KEY (mock_id, section, position)
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mock_id TEXT NOT NULL REFERENCES mocks(id),
    status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'submitted', 'auto_submitted')),
    started_at TEXT NOT NULL,
    submitted_at TEXT,
    violation_count INTEGER NOT NULL DEFAULT 0,
    total_score INTEGER,
    total_max INTEGER,
    result_json TEXT
);

CREATE TABLE IF NOT EXISTS attempt_sections (
    attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
    section TEXT NOT NULL CHECK (section IN ('A', 'B')),
    started_at TEXT,
    ends_at TEXT,
    submitted_at TEXT,
    score INTEGER,
    correct INTEGER,
    wrong INTEGER,
    unattempted INTEGER,
    PRIMARY KEY (attempt_id, section)
);

CREATE TABLE IF NOT EXISTS attempt_answers (
    attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
    question_id TEXT NOT NULL,
    selected INTEGER,
    marked INTEGER NOT NULL DEFAULT 0,
    visited INTEGER NOT NULL DEFAULT 0,
    time_spent INTEGER NOT NULL DEFAULT 0,
    answered_at TEXT,
    PRIMARY KEY (attempt_id, question_id)
);

CREATE TABLE IF NOT EXISTS violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plan_days (
    day INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS plan_progress (
    day INTEGER NOT NULL,
    task_key TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    done_at TEXT,
    PRIMARY KEY (day, task_key)
);

CREATE TABLE IF NOT EXISTS activity_log (
    day TEXT PRIMARY KEY,
    minutes INTEGER NOT NULL DEFAULT 0,
    questions_answered INTEGER NOT NULL DEFAULT 0,
    topics_touched INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_attempts_mock ON attempts(mock_id);
CREATE INDEX IF NOT EXISTS idx_attempt_answers_attempt ON attempt_answers(attempt_id);
CREATE INDEX IF NOT EXISTS idx_violations_attempt ON violations(attempt_id);
CREATE INDEX IF NOT EXISTS idx_questions_topic ON questions(topic);
CREATE INDEX IF NOT EXISTS idx_quiz_attempts_topic ON quiz_attempts(topic_id);
CREATE INDEX IF NOT EXISTS idx_mock_questions_question ON mock_questions(question_id);
