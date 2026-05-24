from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime


@dataclass(slots=True)
class StoryPage:
    page_number: int
    title: str
    content: str
    illustration_prompt: str


@dataclass(slots=True)
class BookDraft:
    book_id: str
    created_at: str
    title: str
    subtitle: str
    theme: str
    tone: str
    age_range: str
    summary: str
    cover_prompt: str
    pages: list[StoryPage] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["pages"] = [asdict(page) for page in self.pages]
        return payload


@dataclass(slots=True)
class PublishResult:
    success: bool
    platform: str
    external_id: str
    published_at: str
    message: str

    @classmethod
    def ok(cls, platform: str, external_id: str, message: str) -> "PublishResult":
        return cls(
            success=True,
            platform=platform,
            external_id=external_id,
            published_at=datetime.now().isoformat(timespec="seconds"),
            message=message,
        )
