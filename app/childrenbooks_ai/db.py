from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Iterator
from uuid import uuid4

from .paths import DATA_DIR, DB_PATH


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DB_PATH

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS series_projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    total_books INTEGER NOT NULL,
                    theme TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS planner_messages (
                    id TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS book_ideas (
                    id TEXT PRIMARY KEY,
                    series_id TEXT NOT NULL,
                    book_index INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    story_background TEXT NOT NULL,
                    protagonist TEXT NOT NULL,
                    main_characters TEXT NOT NULL,
                    plot_summary TEXT NOT NULL,
                    story_style TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    word_count INTEGER NOT NULL,
                    language TEXT NOT NULL,
                    illustration_style TEXT NOT NULL,
                    reader_age TEXT NOT NULL,
                    tone TEXT NOT NULL,
                    story_idea_final TEXT NOT NULL,
                    structured_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(series_id) REFERENCES series_projects(id)
                );

                CREATE TABLE IF NOT EXISTS publish_tasks (
                    id TEXT PRIMARY KEY,
                    book_idea_id TEXT NOT NULL,
                    scheduled_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    task_id TEXT,
                    remote_book_id TEXT,
                    provider TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    started_at TEXT,
                    finished_at TEXT,
                    next_poll_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(book_idea_id) REFERENCES book_ideas(id)
                );

                CREATE TABLE IF NOT EXISTS story_results (
                    id TEXT PRIMARY KEY,
                    publish_task_id TEXT NOT NULL UNIQUE,
                    remote_status TEXT NOT NULL,
                    title TEXT,
                    slug TEXT,
                    cover_image TEXT,
                    summary TEXT,
                    response_json TEXT NOT NULL,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(publish_task_id) REFERENCES publish_tasks(id)
                );

                CREATE TABLE IF NOT EXISTS story_pages (
                    id TEXT PRIMARY KEY,
                    story_result_id TEXT NOT NULL,
                    page_index INTEGER NOT NULL,
                    title TEXT,
                    content TEXT,
                    image_url TEXT,
                    FOREIGN KEY(story_result_id) REFERENCES story_results(id)
                );

                CREATE TABLE IF NOT EXISTS task_events (
                    id TEXT PRIMARY KEY,
                    publish_task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    payload_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(publish_task_id) REFERENCES publish_tasks(id)
                );
                """
            )

    def get_settings(self) -> dict:
        defaults = {
            "childrenbooks_api_key": "",
            "glm_api_key": "",
            "glm_provider": "mock",
            "glm_model": "glm-5.1",
            "childrenbooks_mode": "mock",
            "default_age_range": "4-7",
            "default_style": "watercolor",
            "default_page_count": 8,
            "default_language": "chinese",
            "default_tone": "heartwarming",
            "poll_interval_seconds": 8,
            "planner_summary": "",
        }
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        result = defaults.copy()
        for row in rows:
            result[row["key"]] = json.loads(row["value"])
        return result

    def save_settings(self, payload: dict) -> dict:
        allowed = {
            "childrenbooks_api_key",
            "glm_api_key",
            "glm_provider",
            "glm_model",
            "childrenbooks_mode",
            "default_age_range",
            "default_style",
            "default_page_count",
            "default_language",
            "default_tone",
            "poll_interval_seconds",
        }
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            for key, value in payload.items():
                if key not in allowed:
                    continue
                conn.execute(
                    """
                    INSERT INTO settings(key, value, updated_at)
                    VALUES(?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at
                    """,
                    (key, json.dumps(value, ensure_ascii=False), now),
                )
        return self.get_settings()

    def append_planner_message(self, role: str, content: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO planner_messages(id, role, content, created_at) VALUES(?, ?, ?, ?)",
                (str(uuid4()), role, content, datetime.now().isoformat(timespec="seconds")),
            )

    def list_planner_messages(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, role, content, created_at FROM planner_messages ORDER BY created_at ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_planner_messages(self) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM planner_messages")
            conn.execute("DELETE FROM settings WHERE key = 'planner_summary'")

    def get_planner_summary(self) -> str:
        return str(self.get_settings().get("planner_summary", "") or "")

    def save_planner_summary(self, summary: str) -> None:
        self.save_settings({"planner_summary": summary})

    def create_series(self, series_payload: dict, books: list[dict], schedules: list[str]) -> dict:
        now = datetime.now().isoformat(timespec="seconds")
        series_id = str(uuid4())
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO series_projects(id, name, description, total_books, theme, status, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    series_id,
                    series_payload["name"],
                    series_payload["description"],
                    series_payload["total_books"],
                    series_payload.get("theme", ""),
                    "active",
                    now,
                ),
            )
            for index, book in enumerate(books):
                book_id = str(uuid4())
                task_id = str(uuid4())
                conn.execute(
                    """
                    INSERT INTO book_ideas(
                        id, series_id, book_index, title, story_background, protagonist,
                        main_characters, plot_summary, story_style, page_count, word_count,
                        language, illustration_style, reader_age, tone, story_idea_final,
                        structured_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        book_id,
                        series_id,
                        index + 1,
                        book["title"],
                        book["story_background"],
                        book["protagonist"],
                        json.dumps(book["main_characters"], ensure_ascii=False),
                        book["plot_summary"],
                        book["story_style"],
                        book["page_count"],
                        book["word_count"],
                        book["language"],
                        book["illustration_style"],
                        book["reader_age"],
                        book["tone"],
                        book["story_idea_final"],
                        json.dumps(book, ensure_ascii=False),
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO publish_tasks(
                        id, book_idea_id, scheduled_at, status, idempotency_key, request_id,
                        provider, progress, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        book_id,
                        schedules[index],
                        "scheduled",
                        str(uuid4()),
                        str(uuid4()),
                        "childrenbooks",
                        0,
                        now,
                        now,
                    ),
                )
                self._insert_task_event(
                    conn,
                    task_id,
                    "scheduled",
                    f"Task scheduled for {schedules[index]}",
                    {"scheduledAt": schedules[index]},
                    now,
                )
        return self.get_series_detail(series_id)

    def get_series_detail(self, series_id: str) -> dict:
        with self.connect() as conn:
            series = conn.execute("SELECT * FROM series_projects WHERE id = ?", (series_id,)).fetchone()
            books = conn.execute(
                """
                SELECT b.*, t.id AS task_id, t.scheduled_at, t.status, t.progress, t.remote_book_id
                FROM book_ideas b
                JOIN publish_tasks t ON t.book_idea_id = b.id
                WHERE b.series_id = ?
                ORDER BY b.book_index ASC
                """,
                (series_id,),
            ).fetchall()
        if not series:
            raise KeyError(series_id)
        payload = dict(series)
        payload["books"] = [self._book_row_to_dict(row) for row in books]
        return payload

    def list_series(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*,
                       COUNT(b.id) AS book_count,
                       SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END) AS completed_count
                FROM series_projects s
                LEFT JOIN book_ideas b ON b.series_id = s.id
                LEFT JOIN publish_tasks t ON t.book_idea_id = b.id
                GROUP BY s.id
                ORDER BY s.created_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_tasks(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT t.*, b.title, b.book_index, b.language, b.illustration_style,
                       b.reader_age, b.tone, s.name AS series_name, r.summary, r.cover_image
                FROM publish_tasks t
                JOIN book_ideas b ON b.id = t.book_idea_id
                JOIN series_projects s ON s.id = b.series_id
                LEFT JOIN story_results r ON r.publish_task_id = t.id
                ORDER BY t.scheduled_at ASC
                """
            ).fetchall()
        return [self._decorate_task_payload(dict(row)) for row in rows]

    def get_task(self, task_id: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT t.*, b.title, b.book_index, b.language, b.illustration_style,
                       b.reader_age, b.tone, b.story_idea_final, b.structured_json,
                       s.name AS series_name
                FROM publish_tasks t
                JOIN book_ideas b ON b.id = t.book_idea_id
                JOIN series_projects s ON s.id = b.series_id
                WHERE t.id = ?
                """,
                (task_id,),
            ).fetchone()
            result = conn.execute("SELECT * FROM story_results WHERE publish_task_id = ?", (task_id,)).fetchone()
            pages = []
            events = conn.execute(
                """
                SELECT event_type, message, payload_json, created_at
                FROM task_events
                WHERE publish_task_id = ?
                ORDER BY created_at DESC
                LIMIT 40
                """,
                (task_id,),
            ).fetchall()
            if result:
                pages = conn.execute(
                    "SELECT * FROM story_pages WHERE story_result_id = ? ORDER BY page_index ASC",
                    (result["id"],),
                ).fetchall()
        if not row:
            return None
        payload = self._decorate_task_payload(dict(row))
        payload["story_idea_final"] = row["story_idea_final"]
        payload["structured_json"] = json.loads(row["structured_json"])
        payload["result"] = dict(result) if result else None
        if result:
            payload["result"]["response_json"] = json.loads(result["response_json"])
        payload["pages"] = [dict(page) for page in pages]
        payload["events"] = [
            {
                "event_type": item["event_type"],
                "message": item["message"],
                "payload": json.loads(item["payload_json"]) if item["payload_json"] else None,
                "created_at": item["created_at"],
            }
            for item in events
        ]
        if not payload["events"] and payload.get("last_error"):
            payload["events"].append(
                {
                    "event_type": "error",
                    "message": payload["last_error"],
                    "payload": None,
                    "created_at": payload.get("updated_at") or payload.get("finished_at") or payload.get("scheduled_at"),
                }
            )
        return payload

    def reschedule_task(self, task_id: str, scheduled_at: str) -> dict | None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE publish_tasks
                SET scheduled_at = ?,
                    status = CASE WHEN status IN ('scheduled', 'failed') THEN 'scheduled' ELSE status END,
                    updated_at = ?, last_error = NULL
                WHERE id = ?
                """,
                (scheduled_at, now, task_id),
            )
            self._insert_task_event(
                conn,
                task_id,
                "rescheduled",
                f"Task rescheduled to {scheduled_at}",
                {"scheduledAt": scheduled_at},
                now,
            )
        return self.get_task(task_id)

    def set_task_paused(self, task_id: str, paused: bool) -> dict | None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            row = conn.execute("SELECT id, status FROM publish_tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                return None
            next_status = "paused" if paused else ("scheduled" if row["status"] == "paused" else row["status"])
            conn.execute(
                """
                UPDATE publish_tasks
                SET status = ?,
                    next_poll_at = CASE WHEN ? THEN NULL ELSE next_poll_at END,
                    updated_at = ?
                WHERE id = ?
                """,
                (next_status, 1 if paused else 0, now, task_id),
            )
            self._insert_task_event(
                conn,
                task_id,
                "paused" if paused else "resumed",
                "Task paused by user." if paused else "Task resumed by user.",
                {"status": next_status},
                now,
            )
        return self.get_task(task_id)

    def delete_task(self, task_id: str) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT book_idea_id FROM publish_tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                return False
            book_idea_id = row["book_idea_id"]
            result = conn.execute("SELECT id FROM story_results WHERE publish_task_id = ?", (task_id,)).fetchone()
            if result:
                conn.execute("DELETE FROM story_pages WHERE story_result_id = ?", (result["id"],))
            conn.execute("DELETE FROM story_results WHERE publish_task_id = ?", (task_id,))
            conn.execute("DELETE FROM task_events WHERE publish_task_id = ?", (task_id,))
            conn.execute("DELETE FROM publish_tasks WHERE id = ?", (task_id,))
            series_row = conn.execute("SELECT series_id FROM book_ideas WHERE id = ?", (book_idea_id,)).fetchone()
            conn.execute("DELETE FROM book_ideas WHERE id = ?", (book_idea_id,))
            if series_row:
                remaining = conn.execute(
                    "SELECT COUNT(*) AS count FROM book_ideas WHERE series_id = ?",
                    (series_row["series_id"],),
                ).fetchone()
                if remaining["count"] == 0:
                    conn.execute("DELETE FROM series_projects WHERE id = ?", (series_row["series_id"],))
            return True

    def clear_pending_tasks(self) -> int:
        with self.connect() as conn:
            rows = conn.execute("SELECT id FROM publish_tasks WHERE status != 'completed'").fetchall()
            task_ids = [row["id"] for row in rows]
        count = 0
        for task_id in task_ids:
            if self.delete_task(task_id):
                count += 1
        return count

    def clear_all_tasks(self) -> int:
        with self.connect() as conn:
            rows = conn.execute("SELECT id FROM publish_tasks").fetchall()
            task_ids = [row["id"] for row in rows]
        count = 0
        for task_id in task_ids:
            if self.delete_task(task_id):
                count += 1
        return count

    def mark_task_started(self, task_id: str, remote_task_id: str, remote_book_id: str, status: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE publish_tasks
                SET task_id = ?, remote_book_id = ?, status = ?, progress = 5, started_at = ?, next_poll_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (remote_task_id, remote_book_id, status, now, now, now, task_id),
            )
            self._insert_task_event(
                conn,
                task_id,
                "accepted",
                "ChildrenBooks accepted the publish request.",
                {"remoteTaskId": remote_task_id, "remoteBookId": remote_book_id, "status": status},
                now,
            )

    def update_task_status(
        self,
        task_id: str,
        status: str,
        progress: int,
        next_poll_at: str | None = None,
        error: str | None = None,
        finished: bool = False,
    ) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        finished_at = now if finished else None
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE publish_tasks
                SET status = ?, progress = ?, next_poll_at = ?, last_error = ?, finished_at = COALESCE(?, finished_at), updated_at = ?
                WHERE id = ?
                """,
                (status, progress, next_poll_at, error, finished_at, now, task_id),
            )
            if error:
                self._insert_task_event(
                    conn,
                    task_id,
                    "error",
                    error,
                    {"status": status, "progress": progress, "nextPollAt": next_poll_at},
                    now,
                )
            elif finished:
                self._insert_task_event(
                    conn,
                    task_id,
                    status,
                    f"Task finished with status {status}.",
                    {"status": status, "progress": progress},
                    now,
                )

    def increment_retry(self, task_id: str, error: str, next_poll_at: str | None = None) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE publish_tasks
                SET retry_count = retry_count + 1, last_error = ?, next_poll_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (error, next_poll_at, now, task_id),
            )
            self._insert_task_event(
                conn,
                task_id,
                "retry",
                error,
                {"nextPollAt": next_poll_at},
                now,
            )

    def record_task_event(
        self,
        task_id: str,
        event_type: str,
        message: str,
        payload: dict | None = None,
    ) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            self._insert_task_event(conn, task_id, event_type, message, payload, now)

    def upsert_story_result(self, publish_task_id: str, story: dict) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        result_id = str(uuid4())
        with self.connect() as conn:
            existing = conn.execute("SELECT id FROM story_results WHERE publish_task_id = ?", (publish_task_id,)).fetchone()
            if existing:
                result_id = existing["id"]
                conn.execute(
                    """
                    UPDATE story_results
                    SET remote_status = ?, title = ?, slug = ?, cover_image = ?, summary = ?,
                        response_json = ?, completed_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        story.get("status", "unknown"),
                        story.get("title"),
                        story.get("slug"),
                        story.get("coverImage"),
                        story.get("summary"),
                        json.dumps(story, ensure_ascii=False),
                        story.get("completedAt"),
                        now,
                        result_id,
                    ),
                )
                conn.execute("DELETE FROM story_pages WHERE story_result_id = ?", (result_id,))
            else:
                conn.execute(
                    """
                    INSERT INTO story_results(
                        id, publish_task_id, remote_status, title, slug, cover_image, summary,
                        response_json, completed_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        result_id,
                        publish_task_id,
                        story.get("status", "unknown"),
                        story.get("title"),
                        story.get("slug"),
                        story.get("coverImage"),
                        story.get("summary"),
                        json.dumps(story, ensure_ascii=False),
                        story.get("completedAt"),
                        now,
                    ),
                )

            for page in story.get("pages", []):
                conn.execute(
                    """
                    INSERT INTO story_pages(id, story_result_id, page_index, title, content, image_url)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid4()),
                        result_id,
                        page.get("index", 0),
                        page.get("title"),
                        page.get("content"),
                        page.get("imageUrl"),
                    ),
                )

    def _decorate_task_payload(self, payload: dict) -> dict:
        if "summary" in payload and payload["summary"] is None:
            payload["summary"] = ""
        status = payload.get("status")
        if status == "completed":
            payload["display_status"] = "published"
            payload["display_status_label"] = "已发布"
        elif status == "failed":
            payload["display_status"] = "failed"
            payload["display_status_label"] = "发布失败"
        elif status in {"pending", "processing"}:
            payload["display_status"] = "running"
            payload["display_status_label"] = "发布中"
        else:
            payload["display_status"] = "pending"
            payload["display_status_label"] = "待发布"
        payload["calendar_display_status"] = "published" if status == "completed" else "pending"
        payload["calendar_display_status_label"] = "已发布" if status == "completed" else "待发布"
        return payload

    def _insert_task_event(
        self,
        conn: sqlite3.Connection,
        task_id: str,
        event_type: str,
        message: str,
        payload: dict | None,
        created_at: str,
    ) -> None:
        conn.execute(
            """
            INSERT INTO task_events(id, publish_task_id, event_type, message, payload_json, created_at)
            VALUES(?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                task_id,
                event_type,
                message,
                json.dumps(payload, ensure_ascii=False) if payload is not None else None,
                created_at,
            ),
        )

    def find_due_creation_tasks(self, now_iso: str) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT t.*, b.story_idea_final, b.reader_age, b.illustration_style, b.page_count,
                       b.tone, b.language
                FROM publish_tasks t
                JOIN book_ideas b ON b.id = t.book_idea_id
                WHERE t.status = 'scheduled' AND t.scheduled_at <= ?
                ORDER BY t.scheduled_at ASC
                """,
                (now_iso,),
            ).fetchall()
        return [dict(row) for row in rows]

    def find_polling_tasks(self, now_iso: str) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM publish_tasks
                WHERE status IN ('pending', 'processing') AND COALESCE(next_poll_at, scheduled_at) <= ?
                ORDER BY updated_at ASC
                """,
                (now_iso,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_dashboard_summary(self) -> dict:
        with self.connect() as conn:
            metrics = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_tasks,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_tasks,
                    SUM(CASE WHEN status = 'scheduled' THEN 1 ELSE 0 END) AS queued_tasks,
                    SUM(CASE WHEN status IN ('pending', 'processing') THEN 1 ELSE 0 END) AS running_tasks,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_tasks
                FROM publish_tasks
                """
            ).fetchone()
            theme_rows = conn.execute(
                "SELECT theme, COUNT(*) AS count FROM series_projects GROUP BY theme ORDER BY count DESC, theme ASC"
            ).fetchall()
            style_rows = conn.execute(
                """
                SELECT illustration_style, COUNT(*) AS count
                FROM book_ideas
                GROUP BY illustration_style
                ORDER BY count DESC, illustration_style ASC
                """
            ).fetchall()
            recent_rows = conn.execute(
                """
                SELECT t.id, b.title, s.name AS series_name, t.status, t.scheduled_at, t.progress
                FROM publish_tasks t
                JOIN book_ideas b ON b.id = t.book_idea_id
                JOIN series_projects s ON s.id = b.series_id
                ORDER BY t.updated_at DESC
                LIMIT 8
                """
            ).fetchall()
        return {
            "metrics": dict(metrics),
            "themeBreakdown": [dict(row) for row in theme_rows if row["theme"]],
            "styleBreakdown": [dict(row) for row in style_rows],
            "recentTasks": [dict(row) for row in recent_rows],
        }

    def _task_row_to_dict(self, row: sqlite3.Row) -> dict:
        payload = dict(row)
        if "summary" in payload and payload["summary"] is None:
            payload["summary"] = ""
        payload["display_status"] = "published" if payload.get("status") == "completed" else "pending"
        payload["display_status_label"] = "已发布" if payload["display_status"] == "published" else "待发布"
        return payload

    def _book_row_to_dict(self, row: sqlite3.Row) -> dict:
        payload = dict(row)
        payload["main_characters"] = json.loads(payload["main_characters"])
        return payload

    def _decorate_task_payload(self, payload: dict) -> dict:
        if "summary" in payload and payload["summary"] is None:
            payload["summary"] = ""
        status = payload.get("status")
        if status == "completed":
            payload["display_status"] = "published"
            payload["display_status_label"] = "已发布"
        elif status == "paused":
            payload["display_status"] = "paused"
            payload["display_status_label"] = "已暂停"
        elif status == "failed":
            payload["display_status"] = "failed"
            payload["display_status_label"] = "发布失败"
        elif status in {"pending", "processing"}:
            payload["display_status"] = "running"
            payload["display_status_label"] = "发布中"
        else:
            payload["display_status"] = "pending"
            payload["display_status_label"] = "待发布"
        payload["calendar_display_status"] = "published" if status == "completed" else "pending"
        payload["calendar_display_status_label"] = "已发布" if status == "completed" else ("已暂停" if status == "paused" else "待发布")
        payload["can_pause"] = status in {"scheduled", "failed"}
        payload["can_resume"] = status == "paused"
        return payload
