"""SQLite job history and idempotent export records."""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DATA_DIR
from .currency import currency_from_markdown, normalize_currencies

LOCK = threading.RLock()


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    DATA_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATA_DIR / "dashboard.sqlite3")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, created TEXT, url TEXT, destination TEXT, status TEXT, message TEXT, rows_json TEXT, raw_json TEXT, destination_url TEXT, demo INTEGER)")
    connection.execute("CREATE TABLE IF NOT EXISTS exports (job_id TEXT PRIMARY KEY, destination_url TEXT NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS job_options (job_id TEXT PRIMARY KEY, options_json TEXT NOT NULL)")
    connection.execute("""CREATE TABLE IF NOT EXISTS google_reports (
        job_id TEXT NOT NULL, sheet_id TEXT NOT NULL, url TEXT NOT NULL, published_at TEXT NOT NULL,
        PRIMARY KEY (job_id, sheet_id)
    )""")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create(job_id, url, destination, demo):
    with LOCK, connect() as db:
        db.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (job_id, now(), url, destination, "queued", "Waiting to start", "[]", "{}", "", int(demo)))


def update(job_id, **values):
    with LOCK, connect() as db:
        assignments = ", ".join(f"{name} = ?" for name in values)
        db.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", (*values.values(), job_id))


def get(job_id):
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def history():
    with connect() as db:
        rows = db.execute("""
            SELECT id, created, url, destination, status, message, destination_url, demo,
                   json_extract(rows_json, '$[0].product_name') AS product_name,
                   json_array_length(rows_json) AS row_count
            FROM jobs ORDER BY created DESC LIMIT 50
        """).fetchall()
    return [dict(row) for row in rows]


def exported(job_id):
    with LOCK, connect() as db:
        row = db.execute("SELECT destination_url FROM exports WHERE job_id = ?", (job_id,)).fetchone()
    return row[0] if row else None


def mark_exported(job_id, url):
    with LOCK, connect() as db:
        db.execute("INSERT OR IGNORE INTO exports VALUES (?, ?)", (job_id, url))


def save_options(job_id, options):
    with LOCK, connect() as db:
        db.execute("INSERT INTO job_options VALUES (?, ?)", (job_id, json.dumps(options)))


def options(job_id):
    with connect() as db:
        row = db.execute("SELECT options_json FROM job_options WHERE job_id = ?", (job_id,)).fetchone()
    return json.loads(row[0]) if row else None


def saved_rows(job):
    """Normalize saved rows without changing the stored observations or source responses."""
    rows = normalize_currencies(json.loads(job["rows_json"]))
    if not any("product_name" in row and row.get("currency") is None for row in rows):
        return rows

    responses = json.loads(job["raw_json"])
    # Product extraction stores one response per row, in the same order.
    if not isinstance(responses, list) or len(responses) != len(rows):
        return rows
    for row, response in zip(rows, responses):
        if row.get("currency") is None and row.get("product_name") and isinstance(response, dict):
            data = response.get("data")
            if isinstance(data, dict):
                row["currency"] = currency_from_markdown(
                    data.get("markdown"), row["product_name"], row.get("current_price")
                )
    return rows


def product_records():
    """Read durable observations, including previews and completed legacy product jobs."""
    with connect() as db:
        records = db.execute("""
            SELECT jobs.id, created, rows_json, raw_json, options_json, exports.job_id AS published
            FROM jobs JOIN job_options ON jobs.id = job_options.job_id
            LEFT JOIN exports ON jobs.id = exports.job_id
            WHERE demo = 0 AND rows_json != '[]'
        """).fetchall()
    output = []
    for record in records:
        configuration = json.loads(record["options_json"])
        if configuration.get("mode") == "product":
            output.append({"id": record["id"], "created": record["created"],
                           "rows": saved_rows(record),
                           "destination": configuration.get("destination"),
                           "destination_id": configuration.get("destination_id"),
                           "published": bool(record["published"])})
    return output


def remember_report(job_id, sheet_id, url):
    with LOCK, connect() as db:
        db.execute("INSERT OR REPLACE INTO google_reports VALUES (?, ?, ?, ?)", (job_id, sheet_id, url, now()))


def report_link(job_id):
    with connect() as db:
        row = db.execute("SELECT url FROM google_reports WHERE job_id = ? ORDER BY published_at DESC LIMIT 1",
                         (job_id,)).fetchone()
    return row["url"] if row else ""


def report_jobs(sheet_id):
    with connect() as db:
        rows = db.execute("SELECT job_id FROM google_reports WHERE sheet_id = ?", (sheet_id,)).fetchall()
    return {row["job_id"] for row in rows}
