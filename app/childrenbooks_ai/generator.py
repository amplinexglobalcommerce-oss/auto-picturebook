from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class GeneratedPage:
    index: int
    title: str
    content: str
    image_prompt: str


class MockStoryFactory:
    """Small helper kept for compatibility with the earlier prototype."""

    def create_pages(self, story_idea: str, page_count: int, style: str) -> list[GeneratedPage]:
        pages: list[GeneratedPage] = []
        for index in range(page_count):
            pages.append(
                GeneratedPage(
                    index=index,
                    title=f"第 {index + 1} 页",
                    content=f"{story_idea} 这是适配本地演示的第 {index + 1} 页内容。",
                    image_prompt=f"{style} style children's picture book illustration, page {index + 1}",
                )
            )
        return pages
