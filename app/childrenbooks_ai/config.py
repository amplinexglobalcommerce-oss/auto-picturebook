from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib  # type: ignore[attr-defined]
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


@dataclass(slots=True)
class ProjectConfig:
    name: str
    brand: str
    language: str
    timezone: str


@dataclass(slots=True)
class StorageConfig:
    books_dir: Path
    published_dir: Path
    logs_dir: Path


@dataclass(slots=True)
class ScheduleConfig:
    run_times: list[str]
    poll_interval_seconds: int


@dataclass(slots=True)
class ContentConfig:
    age_range: str
    page_count: int
    themes: list[str]
    tones: list[str]
    title_prefix: str


@dataclass(slots=True)
class PublisherConfig:
    mode: str
    platform: str
    shop_name: str


@dataclass(slots=True)
class AIConfig:
    provider: str
    model: str
    api_key: str


@dataclass(slots=True)
class AppConfig:
    project: ProjectConfig
    storage: StorageConfig
    schedule: ScheduleConfig
    content: ContentConfig
    publisher: PublisherConfig
    ai: AIConfig


def _resolve_path(base_dir: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base_dir / path).resolve()


def load_config(config_path: str | Path) -> AppConfig:
    config_file = Path(config_path).resolve()
    base_dir = config_file.parent

    if tomllib is not None:
        with config_file.open("rb") as fh:
            raw = tomllib.load(fh)
    else:
        raw = _load_simple_toml(config_file.read_text(encoding="utf-8"))

    storage = raw["storage"]

    return AppConfig(
        project=ProjectConfig(**raw["project"]),
        storage=StorageConfig(
            books_dir=_resolve_path(base_dir, storage["books_dir"]),
            published_dir=_resolve_path(base_dir, storage["published_dir"]),
            logs_dir=_resolve_path(base_dir, storage["logs_dir"]),
        ),
        schedule=ScheduleConfig(**raw["schedule"]),
        content=ContentConfig(**raw["content"]),
        publisher=PublisherConfig(**raw["publisher"]),
        ai=AIConfig(**raw["ai"]),
    )


def ensure_directories(config: AppConfig) -> None:
    for path in (
        config.storage.books_dir,
        config.storage.published_dir,
        config.storage.logs_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)


def _load_simple_toml(content: str) -> dict:
    data: dict[str, dict] = {}
    current_section: str | None = None

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1].strip()
            data[current_section] = {}
            continue
        if "=" not in line or current_section is None:
            continue

        key, value = [part.strip() for part in line.split("=", 1)]
        data[current_section][key] = _parse_toml_value(value)

    return data


def _parse_toml_value(value: str):
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip('"') for item in inner.split(",")]
    if value.isdigit():
        return int(value)
    return value
