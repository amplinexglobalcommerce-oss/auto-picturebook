from __future__ import annotations

from datetime import datetime, timedelta

from .childrenbooks_api import ApiClientError, ChildrenBooksClient
from .db import Database
from .glm_client import GLMClient, GLMClientError
from .planner import IdeaPlanner


class AppService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.planner = IdeaPlanner()
        self._client: ChildrenBooksClient | None = None
        self._client_key: tuple[str, str] | None = None
        self._glm_client: GLMClient | None = None
        self._glm_key: tuple[str, str] | None = None

    def get_settings(self) -> dict:
        settings = self.db.get_settings()
        return {
            **settings,
            "childrenbooks_api_key_masked": self._mask(settings.get("childrenbooks_api_key", "")),
            "glm_api_key_masked": self._mask(settings.get("glm_api_key", "")),
        }

    def save_settings(self, payload: dict) -> dict:
        self.db.save_settings(payload)
        return self.get_settings()

    def planner_chat(self, message: str) -> dict:
        self.db.append_planner_message("user", message)
        response = self._planner_chat_response(message)
        self.db.append_planner_message("assistant", response["assistantMessage"])
        self._refresh_planner_summary()
        response["messages"] = self.db.list_planner_messages()
        response["context"] = self.planner_context()
        return response

    def planner_context(self) -> dict:
        history = self.db.list_planner_messages()
        summary = self.db.get_planner_summary()
        recent_chat = history[-10:]
        recent_plan = history[-12:]
        return {
            "historyCount": len(history),
            "summaryEnabled": bool(summary),
            "summaryChars": len(summary),
            "chatWindowCount": len(recent_chat),
            "planWindowCount": len(recent_plan),
            "effectiveChatCount": len(recent_chat) + (1 if summary else 0),
            "effectivePlanCount": len(recent_plan) + (1 if summary else 0),
        }

    def build_plan_preview(self, payload: dict) -> dict:
        defaults = self.db.get_settings()
        if payload.get("series") and payload.get("books") and payload.get("schedules"):
            return self.planner.build_series_plan(payload, defaults)
        if defaults.get("glm_provider") == "glm-5.1" and defaults.get("glm_api_key"):
            try:
                return self._glm_build_series_plan(payload, defaults)
            except GLMClientError:
                pass
        return self.planner.build_series_plan(payload, defaults)

    def create_series_from_plan(self, payload: dict) -> dict:
        plan = self.build_plan_preview(payload)
        return self.db.create_series(plan["series"], plan["books"], plan["schedules"])

    def list_series(self) -> list[dict]:
        return self.db.list_series()

    def list_tasks(self) -> list[dict]:
        return self.db.list_tasks()

    def clear_planner_messages(self) -> list[dict]:
        self.db.clear_planner_messages()
        return []

    def get_task(self, task_id: str) -> dict | None:
        return self.db.get_task(task_id)

    def dashboard(self) -> dict:
        return self.db.get_dashboard_summary()

    def calendar_events(self) -> list[dict]:
        tasks = self.db.list_tasks()
        return [
            {
                "id": task["id"],
                "title": task["title"],
                "start": task["scheduled_at"],
                "displayStatus": task["calendar_display_status"],
                "displayStatusLabel": task["calendar_display_status_label"],
                "rawStatus": task["status"],
                "progress": task["progress"],
                "seriesName": task["series_name"],
            }
            for task in tasks
        ]

    def reschedule_task(self, task_id: str, scheduled_at: str) -> dict | None:
        return self.db.reschedule_task(task_id, scheduled_at)

    def set_task_paused(self, task_id: str, paused: bool) -> dict | None:
        return self.db.set_task_paused(task_id, paused)

    def delete_task(self, task_id: str) -> bool:
        return self.db.delete_task(task_id)

    def clear_pending_tasks(self) -> int:
        return self.db.clear_pending_tasks()

    def clear_all_tasks(self) -> int:
        return self.db.clear_all_tasks()

    def run_due_work(self) -> dict:
        now_iso = datetime.now().isoformat(timespec="seconds")
        created = 0
        polled = 0
        for task in self.db.find_due_creation_tasks(now_iso):
            self._submit_task(task)
            created += 1
        for task in self.db.find_polling_tasks(now_iso):
            self._poll_task(task)
            polled += 1
        return {"created": created, "polled": polled}

    def seed_demo_data(self) -> None:
        if self.db.list_series():
            return
        payload = {
            "seriesName": "公主故事系列",
            "theme": "公主冒险",
            "totalBooks": 8,
            "description": "八册公主主题故事绘本，每册围绕一种成长品质。",
            "startDate": datetime.now().strftime("%Y-%m-%d"),
            "publishTime": "09:00",
            "intervalDays": 2,
        }
        self.create_series_from_plan(payload)

    def _planner_chat_response(self, message: str) -> dict:
        settings = self.db.get_settings()
        if settings.get("glm_provider") == "glm-5.1" and settings.get("glm_api_key"):
            try:
                content = self._get_glm_client().chat(
                    messages=self._build_planner_messages(message),
                    temperature=0.7,
                    max_tokens=2000,
                )
                return {
                    "assistantMessage": content,
                    "suggestedBrief": self.planner.chat(message)["suggestedBrief"],
                }
            except GLMClientError as exc:
                fallback = self.planner.chat(message)
                fallback["assistantMessage"] += f"\n\n[GLM 调用失败，已回退到本地规划器：{exc}]"
                return fallback
        return self.planner.chat(message)

    def _glm_build_series_plan(self, payload: dict, defaults: dict) -> dict:
        prompt_payload = {
            "seriesName": payload.get("seriesName") or "未命名绘本系列",
            "theme": payload.get("theme") or "童话成长",
            "totalBooks": int(payload.get("totalBooks") or 6),
            "description": payload.get("description") or "",
            "startDate": payload.get("startDate") or datetime.now().strftime("%Y-%m-%d"),
            "publishTime": payload.get("publishTime") or "09:00",
            "intervalDays": int(payload.get("intervalDays") or 3),
            "ageRange": payload.get("ageRange") or defaults.get("default_age_range") or "4-7",
            "tone": payload.get("tone") or defaults.get("default_tone") or "heartwarming",
            "pageCount": int(payload.get("pageCount") or defaults.get("default_page_count") or 8),
            "style": payload.get("illustrationStyle") or defaults.get("default_style") or "watercolor",
            "language": payload.get("language") or defaults.get("default_language") or "chinese",
        }
        conversation = self.db.list_planner_messages()[-12:]
        summary = self.db.get_planner_summary()
        messages = [
            {
                "role": "system",
                "content": (
                    "你是儿童绘本系列策划助手。请根据发布计划参数和已有对话，产出最终可执行的绘本计划。"
                    "请输出纯 JSON，不要带 markdown。"
                    "返回结构必须是 {series, books, schedules}。"
                    "series 必须包含 name, description, theme, total_books。"
                    "books 中每个元素必须包含 title, story_background, protagonist, main_characters, "
                    "plot_summary, story_style, page_count, word_count, language, illustration_style, reader_age, tone, story_idea_final。"
                    "main_characters 必须是数组，每个元素为 {name, role, appearance}，appearance 要具体、稳定、可用于后续生图。"
                    "每册都必须完整补齐 ChildrenBooks API 所需字段：storyIdea 对应 story_idea_final，"
                    "ageRange 对应 reader_age，style 对应 illustration_style，pageCount 对应 page_count，tone 对应 tone，language 对应 language。"
                    "schedules 必须是 ISO datetime 字符串数组，数量与 books 相同，并严格按照发布计划参数生成。"
                ),
            },
            {"role": "user", "content": f"发布计划参数如下：{prompt_payload}"},
        ]
        if summary:
            messages.append({"role": "system", "content": f"更早对话摘要：{summary}"})
        for item in conversation:
            messages.append({"role": item["role"], "content": item["content"]})
        messages.append(
            {
                "role": "user",
                "content": "请基于上面的对话内容和发布计划参数，生成最终系列计划 JSON。不要省略任何一册，也不要省略任何必填字段。",
            }
        )
        result = self._get_glm_client().chat_json(messages=messages, temperature=0.6, max_tokens=5000)
        return self.planner.build_series_plan(result, defaults)

    def _build_planner_messages(self, latest_user_message: str) -> list[dict]:
        history = self.db.list_planner_messages()[-10:]
        summary = self.db.get_planner_summary()
        messages = [
            {
                "role": "system",
                "content": (
                    "你是儿童绘本系列策划助手。目标是和用户一起逐步确定一套可发布的绘本系列方案。"
                    "回答要简洁、专业、具体，优先帮助用户补齐缺失条件。"
                    "当信息不足时，提出 2-4 个最关键的问题即可，不要长篇重复总结。"
                    "注意角色外观描述要稳定且适合后续生成插画。"
                ),
            }
        ]
        if summary:
            messages.append({"role": "system", "content": f"更早对话摘要：{summary}"})
        for item in history:
            messages.append({"role": item["role"], "content": item["content"]})
        if not history or history[-1]["content"] != latest_user_message:
            messages.append({"role": "user", "content": latest_user_message})
        return messages

    def _refresh_planner_summary(self) -> None:
        history = self.db.list_planner_messages()
        if len(history) <= 12:
            return
        older = history[:-10]
        lines = []
        for item in older[-12:]:
            prefix = "用户" if item["role"] == "user" else "AI"
            content = " ".join(item["content"].split())
            if len(content) > 80:
                content = f"{content[:80]}..."
            lines.append(f"{prefix}：{content}")
        summary = "；".join(lines)
        if len(summary) > 1200:
            summary = f"{summary[:1200]}..."
        self.db.save_planner_summary(summary)

    def _submit_task(self, task: dict) -> None:
        client = self._get_client()
        request_payload = {
            "storyIdea": task["story_idea_final"],
            "ageRange": task["reader_age"],
            "style": task["illustration_style"],
            "pageCount": task["page_count"],
            "tone": task["tone"],
            "language": task["language"],
        }
        self.db.record_task_event(
            task["id"],
            "publish_attempt",
            "Submitting publish request to ChildrenBooks.",
            request_payload,
        )
        try:
            accepted = client.create_story(
                request_payload,
                idempotency_key=task["idempotency_key"],
                request_id=task["request_id"],
            )
            self.db.mark_task_started(task["id"], accepted["taskId"], accepted["bookId"], accepted["status"])
        except ApiClientError as exc:
            next_poll = None
            if exc.retry_after:
                next_poll = (datetime.now() + timedelta(seconds=exc.retry_after)).isoformat(timespec="seconds")
            self.db.update_task_status(task["id"], "failed", task["progress"], next_poll_at=next_poll, error=str(exc))
            if next_poll:
                self.db.increment_retry(task["id"], str(exc), next_poll)
            else:
                self.db.record_task_event(task["id"], "failed", str(exc))

    def _poll_task(self, task: dict) -> None:
        if not task.get("remote_book_id"):
            return
        client = self._get_client()
        try:
            story = client.get_story(task["remote_book_id"], task["request_id"])
            status = story.get("status", "unknown")
            progress = int(story.get("progress") or 0)
            next_poll = None
            finished = False
            if status in {"pending", "processing"}:
                interval = int(self.db.get_settings()["poll_interval_seconds"])
                next_poll = (datetime.now() + timedelta(seconds=interval)).isoformat(timespec="seconds")
            if status == "completed":
                finished = True
                progress = 100
                self.db.upsert_story_result(task["id"], story)
            elif status == "failed":
                finished = True
                self.db.upsert_story_result(task["id"], story)
            self.db.record_task_event(
                task["id"],
                "poll",
                f"Polled ChildrenBooks status: {status}.",
                {"status": status, "progress": progress},
            )
            self.db.update_task_status(task["id"], status, progress, next_poll_at=next_poll, error=story.get("errorMessage"), finished=finished)
        except ApiClientError as exc:
            next_poll = (datetime.now() + timedelta(seconds=15)).isoformat(timespec="seconds")
            self.db.increment_retry(task["id"], str(exc), next_poll)

    def _get_glm_client(self) -> GLMClient:
        settings = self.db.get_settings()
        key = settings.get("glm_api_key", "")
        model = settings.get("glm_model", "glm-5.1")
        cache_key = (key, model)
        if self._glm_client is None or self._glm_key != cache_key:
            self._glm_client = GLMClient(api_key=key, model=model)
            self._glm_key = cache_key
        return self._glm_client

    def _get_client(self) -> ChildrenBooksClient:
        settings = self.db.get_settings()
        key = settings.get("childrenbooks_api_key", "")
        mode = settings.get("childrenbooks_mode", "mock")
        cache_key = (key, mode)
        if self._client is None or self._client_key != cache_key:
            self._client = ChildrenBooksClient(api_key=key, mode=mode)
            self._client_key = cache_key
        return self._client

    def _mask(self, value: str) -> str:
        if not value:
            return ""
        if len(value) <= 8:
            return "*" * len(value)
        return f"{value[:6]}...{value[-4:]}"
