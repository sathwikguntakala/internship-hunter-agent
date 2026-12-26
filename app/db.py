"""SQLite storage for settings, jobs, runs, the agent trace and the fetch cache."""
import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT, fetched REAL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, status TEXT, error TEXT, created REAL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, run_id TEXT, message TEXT, created REAL);
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, run_id TEXT, status TEXT, score REAL, data TEXT, letter TEXT,
  warnings TEXT, created REAL, updated REAL);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    with connect() as c:
        c.executescript(SCHEMA)
        # A background run cannot survive a restart, so don't leave it "running" forever.
        c.execute("UPDATE runs SET status='failed', error='The server restarted during this run.' "
                  "WHERE status='running'")


def get_setting(key, default=None):
    with connect() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(key, value):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))


def cache_get(key, max_age):
    with connect() as c:
        row = c.execute("SELECT * FROM cache WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row and time.time() - row["fetched"] < max_age else None


def cache_set(key, value):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)", (key, json.dumps(value), time.time()))


def create_run(run_id):
    with connect() as c:
        c.execute("INSERT INTO runs VALUES (?,?,?,?)", (run_id, "running", None, time.time()))


def set_run(run_id, status, error=None):
    with connect() as c:
        c.execute("UPDATE runs SET status=?, error=? WHERE id=?", (status, error, run_id))


def get_run(run_id=None):
    with connect() as c:
        if run_id:
            row = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        else:
            row = c.execute("SELECT * FROM runs ORDER BY created DESC LIMIT 1").fetchone()
        if not row:
            return None
        events = c.execute("SELECT message, created FROM events WHERE run_id=? ORDER BY id", (row["id"],))
        return {**dict(row), "events": [dict(e) for e in events]}


def any_running():
    with connect() as c:
        return c.execute("SELECT 1 FROM runs WHERE status='running'").fetchone() is not None


def log(run_id, message):
    with connect() as c:
        c.execute("INSERT INTO events (run_id, message, created) VALUES (?,?,?)",
                  (run_id, message, time.time()))


def save_job(job, run_id, status, letter="", warnings=()):
    now = time.time()
    with connect() as c:
        c.execute(
            """INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET run_id=excluded.run_id, status=excluded.status,
               score=excluded.score, data=excluded.data, letter=excluded.letter,
               warnings=excluded.warnings, updated=excluded.updated""",
            (job["id"], run_id, status, job["score"], json.dumps(job), letter,
             json.dumps(list(warnings)), now, now))


def update_job(job_id, **fields):
    cols = ", ".join(f"{k}=?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE jobs SET {cols}, updated=? WHERE id=?",
                  (*fields.values(), time.time(), job_id))


def _job(row):
    return {**json.loads(row["data"]), "run_id": row["run_id"], "status": row["status"],
            "letter": row["letter"], "warnings": json.loads(row["warnings"] or "[]")}


def get_job(job_id):
    with connect() as c:
        row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return _job(row) if row else None


def list_jobs():
    with connect() as c:
        return [_job(r) for r in c.execute("SELECT * FROM jobs ORDER BY score DESC")]


def handled_ids():
    """Jobs that already have a draft or a decision, so a new run must not repeat them."""
    with connect() as c:
        return {r["id"] for r in c.execute("SELECT id FROM jobs WHERE status!='found'")}


def clear_samples():
    """Sample jobs must never sit in the same list as real ones, or block a second demo."""
    with connect() as c:
        c.execute("DELETE FROM jobs WHERE json_extract(data, '$.source')='Sample'")
