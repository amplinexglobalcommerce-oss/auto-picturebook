from __future__ import annotations

import json
from json import JSONDecodeError
import re
import socket
import time
from urllib import error, request


class GLMClientError(Exception):
    pass


class GLMClient:
    endpoint = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

    def __init__(self, api_key: str, model: str = "glm-5.1", timeout_seconds: int = 180, max_retries: int = 1) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def chat(self, messages: list[dict], temperature: float = 0.7, max_tokens: int = 3000) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = request.Request(
            url=self.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with request.urlopen(req, timeout=self.timeout_seconds) as response:
                    raw = json.loads(response.read().decode("utf-8"))
                break
            except error.HTTPError as exc:
                detail = exc.read().decode("utf-8")
                raise GLMClientError(detail or f"HTTP {exc.code}") from exc
            except (error.URLError, TimeoutError, socket.timeout) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    reason = getattr(exc, "reason", None) or str(exc)
                    raise GLMClientError(f"GLM request timed out or failed: {reason}") from exc
                time.sleep(1.2 * (attempt + 1))
        else:  # pragma: no cover
            raise GLMClientError("GLM request failed unexpectedly.")

        try:
            return raw["choices"][0]["message"]["content"]
        except Exception as exc:  # pragma: no cover
            raise GLMClientError(f"Unexpected GLM response: {raw}") from exc

    def chat_json(self, messages: list[dict], temperature: float = 0.4, max_tokens: int = 6000) -> dict:
        content = self.chat(messages=messages, temperature=temperature, max_tokens=max_tokens)
        try:
            return self._extract_json(content)
        except JSONDecodeError as exc:
            preview = content[:400].replace("\n", " ")
            raise GLMClientError(f"GLM returned non-JSON content: {preview}") from exc

    def _extract_json(self, content: str) -> dict:
        stripped = content.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            return json.loads(stripped)

        fenced = re.search(r"```json\s*(\{.*\})\s*```", content, re.DOTALL)
        if fenced:
            return json.loads(fenced.group(1))

        braces = re.search(r"(\{.*\})", content, re.DOTALL)
        if braces:
            return json.loads(braces.group(1))

        raise GLMClientError("GLM did not return valid JSON.")
