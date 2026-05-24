from __future__ import annotations

from datetime import datetime, timedelta
import json
from json import JSONDecodeError
import ssl
from urllib import error, request
from uuid import uuid4


class ApiClientError(Exception):
    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ChildrenBooksClient:
    base_url = "https://api.childrenbooks.online"

    def __init__(self, api_key: str, mode: str = "mock") -> None:
        self.api_key = api_key
        self.mode = mode
        self._mock_jobs: dict[str, dict] = {}

    def create_story(self, payload: dict, idempotency_key: str, request_id: str) -> dict:
        if self.mode == "mock" or not self.api_key:
            task_id = str(uuid4())
            book_id = str(uuid4())
            self._mock_jobs[book_id] = {
                "taskId": task_id,
                "bookId": book_id,
                "status": "pending",
                "payload": payload,
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "readyAt": (datetime.now() + timedelta(seconds=12)).isoformat(timespec="seconds"),
            }
            return {"taskId": task_id, "bookId": book_id, "status": "pending"}

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.base_url}/v1/stories",
            data=body,
            method="POST",
            headers={
                "content-type": "application/json",
                "accept": "application/json",
                "user-agent": "ChildrenBooksLocalConsole/1.0",
                "x-api-key": self.api_key,
                "Idempotency-Key": idempotency_key,
                "X-Request-Id": request_id,
            },
        )
        try:
            with self._open(req) as response:
                return self._decode_api_response(response.read().decode("utf-8"), response.headers, "create story")
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            retry_after = exc.headers.get("retry-after")
            message = self._normalize_error_body(raw, exc.code)
            raise ApiClientError(message, int(retry_after) if retry_after else None) from exc
        except error.URLError as exc:
            raise ApiClientError(str(exc.reason)) from exc
        except OSError as exc:
            raise ApiClientError(f"{exc.__class__.__name__}: {exc}") from exc

    def get_story(self, book_id: str, request_id: str) -> dict:
        if self.mode == "mock" or not self.api_key:
            return self._mock_story(book_id)

        req = request.Request(
            url=f"{self.base_url}/v1/stories/{book_id}",
            method="GET",
            headers={
                "accept": "application/json",
                "user-agent": "ChildrenBooksLocalConsole/1.0",
                "x-api-key": self.api_key,
                "X-Request-Id": request_id,
            },
        )
        try:
            with self._open(req) as response:
                return self._decode_api_response(response.read().decode("utf-8"), response.headers, "get story")
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            raise ApiClientError(self._normalize_error_body(raw, exc.code)) from exc
        except error.URLError as exc:
            raise ApiClientError(str(exc.reason)) from exc
        except OSError as exc:
            raise ApiClientError(f"{exc.__class__.__name__}: {exc}") from exc

    def _open(self, req: request.Request):
        try:
            context = ssl.create_default_context()
            return request.urlopen(req, timeout=30, context=context)
        except FileNotFoundError:
            insecure = ssl._create_unverified_context()
            return request.urlopen(req, timeout=30, context=insecure)

    def _decode_api_response(self, raw: str, headers, action: str) -> dict:
        content_type = str(headers.get("Content-Type", "") or "").lower()
        if self._looks_like_security_checkpoint(raw, content_type):
            raise ApiClientError(
                "ChildrenBooks API request was blocked by Vercel Security Checkpoint. "
                "The endpoint is asking for browser verification, so direct server-side publishing is currently blocked."
            )
        try:
            return json.loads(raw)["data"]
        except JSONDecodeError as exc:
            snippet = raw[:300].replace("\n", " ").strip()
            raise ApiClientError(
                f"ChildrenBooks API returned non-JSON content during {action}: {snippet}"
            ) from exc

    def _normalize_error_body(self, raw: str, status_code: int) -> str:
        if self._looks_like_security_checkpoint(raw, ""):
            return (
                f"HTTP {status_code}: ChildrenBooks API request was blocked by Vercel Security Checkpoint. "
                "The endpoint is asking for browser verification, so direct server-side publishing is currently blocked."
            )
        compact = raw[:500].replace("\n", " ").strip()
        return compact or f"HTTP {status_code}"

    def _looks_like_security_checkpoint(self, raw: str, content_type: str) -> bool:
        lowered = raw.lower()
        return (
            "vercel security checkpoint" in lowered
            or "we're verifying your browser" in lowered
            or ("text/html" in content_type and "<html" in lowered)
        )

    def _mock_story(self, book_id: str) -> dict:
        job = self._mock_jobs.get(book_id)
        if not job:
            raise ApiClientError(f"Mock story {book_id} not found")

        now = datetime.now()
        ready_at = datetime.fromisoformat(job["readyAt"])
        payload = job["payload"]
        progress = 100 if now >= ready_at else max(10, int((12 - (ready_at - now).total_seconds()) / 12 * 100))
        status = "completed" if now >= ready_at else ("processing" if progress >= 30 else "pending")
        pages = []
        if status == "completed":
            for index in range(payload["pageCount"]):
                pages.append(
                    {
                        "index": index,
                        "title": f"第 {index + 1} 页",
                        "content": f"{payload['storyIdea']} 这是第 {index + 1} 页的示例正文。",
                        "imageUrl": f"https://images.childrenbooks.online/mock/{book_id}/{index}.png",
                    }
                )

        return {
            "id": book_id,
            "title": payload["storyIdea"][:18],
            "slug": book_id[:8],
            "coverImage": f"https://images.childrenbooks.online/mock/{book_id}/cover.png" if status == "completed" else None,
            "summary": payload["storyIdea"][:160],
            "storyIdea": payload["storyIdea"],
            "ageRange": payload["ageRange"],
            "style": payload["style"],
            "pageCount": payload["pageCount"],
            "tone": payload["tone"],
            "language": payload["language"],
            "source": "api",
            "storageProvider": "mock",
            "createdAt": job["createdAt"],
            "updatedAt": now.isoformat(timespec="seconds"),
            "status": status,
            "progress": 100 if status == "completed" else progress,
            "errorMessage": None,
            "completedAt": now.isoformat(timespec="seconds") if status == "completed" else None,
            "pages": pages,
        }
