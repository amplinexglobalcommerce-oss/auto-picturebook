from __future__ import annotations

from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler
import json
from urllib.parse import urlparse

from .paths import STATIC_DIR


class ChildrenBooksRequestHandler(SimpleHTTPRequestHandler):
    app = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def do_GET(self) -> None:
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/api/settings":
                return self._json(self.app.service.get_settings())
            if parsed.path == "/api/planner/messages":
                return self._json(self.app.db.list_planner_messages())
            if parsed.path == "/api/planner/context":
                return self._json(self.app.service.planner_context())
            if parsed.path == "/api/dashboard":
                return self._json(self.app.service.dashboard())
            if parsed.path == "/api/calendar/events":
                return self._json(self.app.service.calendar_events())
            if parsed.path == "/api/series":
                return self._json(self.app.service.list_series())
            if parsed.path == "/api/tasks":
                return self._json(self.app.service.list_tasks())
            if parsed.path.startswith("/api/tasks/"):
                task_id = parsed.path.split("/")[-1]
                payload = self.app.service.get_task(task_id)
                if payload is None:
                    return self._json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                return self._json(payload)
            if parsed.path == "/api/worker/run":
                return self._json(self.app.service.run_due_work())
            return super().do_GET()
        except Exception as exc:
            return self._server_error(exc)

    def do_POST(self) -> None:
        try:
            parsed = urlparse(self.path)
            payload = self._read_json()
            if parsed.path == "/api/settings":
                return self._json(self.app.service.save_settings(payload))
            if parsed.path == "/api/planner/chat":
                return self._json(self.app.service.planner_chat(payload.get("message", "")))
            if parsed.path == "/api/planner/preview":
                return self._json(self.app.service.build_plan_preview(payload))
            if parsed.path == "/api/planner/clear":
                return self._json(self.app.service.clear_planner_messages())
            if parsed.path == "/api/series":
                return self._json(self.app.service.create_series_from_plan(payload))
            if parsed.path == "/api/tasks/clear-pending":
                return self._json({"deleted": self.app.service.clear_pending_tasks()})
            if parsed.path == "/api/tasks/clear-all":
                return self._json({"deleted": self.app.service.clear_all_tasks()})
            if parsed.path.startswith("/api/tasks/") and parsed.path.endswith("/pause"):
                task_id = parsed.path.split("/")[-2]
                item = self.app.service.set_task_paused(task_id, True)
                return self._json(item or {"error": "Not found"}, status=HTTPStatus.OK if item else HTTPStatus.NOT_FOUND)
            if parsed.path.startswith("/api/tasks/") and parsed.path.endswith("/resume"):
                task_id = parsed.path.split("/")[-2]
                item = self.app.service.set_task_paused(task_id, False)
                return self._json(item or {"error": "Not found"}, status=HTTPStatus.OK if item else HTTPStatus.NOT_FOUND)
            if parsed.path.startswith("/api/tasks/") and parsed.path.endswith("/reschedule"):
                task_id = parsed.path.split("/")[-2]
                item = self.app.service.reschedule_task(task_id, payload["scheduledAt"])
                return self._json(item or {"error": "Not found"}, status=HTTPStatus.OK if item else HTTPStatus.NOT_FOUND)
            return self._json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            return self._server_error(exc)

    def do_DELETE(self) -> None:
        try:
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/tasks/"):
                task_id = parsed.path.split("/")[-1]
                ok = self.app.service.delete_task(task_id)
                return self._json({"deleted": ok}, status=HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND)
            return self._json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            return self._server_error(exc)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.end_headers()

    def end_headers(self) -> None:
        self._send_cors_headers()
        super().end_headers()

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        return json.loads(raw or "{}")

    def _json(self, payload: dict | list, status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _server_error(self, exc: Exception) -> None:
        message = str(exc) or exc.__class__.__name__
        self.log_error("API error: %s", message)
        return self._json({"error": message}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
