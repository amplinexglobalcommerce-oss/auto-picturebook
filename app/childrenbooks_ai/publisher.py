from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from shutil import copy2

from .config import AppConfig
from .models import BookDraft, PublishResult


class DryRunPublisher:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def publish(self, draft: BookDraft, draft_dir: Path) -> PublishResult:
        published_dir = self.config.storage.published_dir / draft.book_id
        published_dir.mkdir(parents=True, exist_ok=True)

        for filename in ("book.md", "metadata.json"):
            copy2(draft_dir / filename, published_dir / filename)

        result = PublishResult.ok(
            platform=self.config.publisher.platform,
            external_id=f"{self.config.publisher.shop_name}-{draft.book_id}",
            message="dry-run publish completed",
        )

        result_path = published_dir / "publish_result.json"
        result_path.write_text(
            json.dumps(asdict(result), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return result


def append_run_log(logs_dir: Path, payload: dict) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    line = json.dumps(payload, ensure_ascii=False)
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
