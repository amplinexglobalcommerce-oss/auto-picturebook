from __future__ import annotations

from datetime import datetime, timedelta
import re


AGE_DEFAULT = "4-7"
STYLE_DEFAULT = "watercolor"
LANGUAGE_DEFAULT = "chinese"
TONE_DEFAULT = "heartwarming"


class IdeaPlanner:
    def chat(self, message: str) -> dict:
        book_count = self._extract_book_count(message)
        subject = self._extract_subject(message)
        reply = (
            f"我先把这个方向整理成一个可发布系列：主题先按“{subject}”处理，计划 {book_count} 册。"
            " 你可以继续补充主人公姓名、角色设定、情节方向，或让我继续追问 ChildrenBooks API 需要的字段。"
        )
        return {
            "assistantMessage": reply,
            "suggestedBrief": {
                "seriesName": f"{subject}成长绘本系列",
                "theme": subject,
                "totalBooks": book_count,
                "description": f"围绕{subject}展开的系列绘本，每册独立成篇但共享统一世界观。",
            },
        }

    def build_series_plan(self, payload: dict, defaults: dict) -> dict:
        if payload.get("series") and payload.get("books") and payload.get("schedules"):
            normalized_books = [self._normalize_book(book, index) for index, book in enumerate(payload["books"])]
            return {
                "series": payload["series"],
                "books": normalized_books,
                "schedules": payload["schedules"],
            }

        series_name = payload.get("seriesName") or "未命名绘本系列"
        theme = payload.get("theme") or "童话成长"
        total_books = int(payload.get("totalBooks") or 6)
        page_count = int(payload.get("pageCount") or defaults.get("default_page_count") or 8)
        age_range = payload.get("ageRange") or defaults.get("default_age_range") or AGE_DEFAULT
        illustration_style = payload.get("illustrationStyle") or defaults.get("default_style") or STYLE_DEFAULT
        language = payload.get("language") or defaults.get("default_language") or LANGUAGE_DEFAULT
        tone = payload.get("tone") or defaults.get("default_tone") or TONE_DEFAULT
        start_date = payload.get("startDate") or datetime.now().strftime("%Y-%m-%d")
        publish_time = payload.get("publishTime") or "09:00"
        interval_days = int(payload.get("intervalDays") or 3)
        protagonist = self._resolve_protagonist_name(payload.get("protagonist"), theme)

        books = []
        schedules = []
        current = datetime.fromisoformat(f"{start_date}T{publish_time}:00")
        for index in range(total_books):
            title = f"{series_name} 第{index + 1}册：{self._book_suffix(theme, index)}"
            main_characters = self._character_descriptions(protagonist, index)
            plot = (
                f"{protagonist}与{main_characters[1]['name']}在{theme}世界中经历一次新的挑战，"
                "学会理解自己、帮助他人，并在结尾获得明确的成长收获。"
            )
            character_block = "；".join(
                f"{character['name']}（{character['role']}）：{character['appearance']}"
                for character in main_characters
            )
            story_idea_final = (
                f"请创作一本儿童绘本，标题倾向为《{title}》。故事背景设定在{theme}世界。"
                f"主要角色包括：{character_block}。核心情节是：{plot}。"
                f"整体风格{tone}，适合{age_range}岁儿童，使用{language}，总页数{page_count}页，"
                f"插画风格为{illustration_style}。文字要适合亲子共读，结尾温暖有启发。"
            )
            books.append(
                {
                    "title": title,
                    "story_background": f"故事发生在{theme}主题下的童话国度，充满明亮、细腻、适合儿童理解的魔法日常。",
                    "protagonist": protagonist,
                    "main_characters": main_characters,
                    "plot_summary": plot,
                    "story_style": tone,
                    "page_count": page_count,
                    "word_count": page_count * 80,
                    "language": language,
                    "illustration_style": illustration_style,
                    "reader_age": age_range,
                    "tone": tone,
                    "story_idea_final": story_idea_final,
                }
            )
            schedules.append(current.isoformat(timespec="seconds"))
            current += timedelta(days=interval_days)

        return {
            "series": {
                "name": series_name,
                "description": payload.get("description") or f"围绕{theme}展开的 {total_books} 册系列绘本计划。",
                "theme": theme,
                "total_books": total_books,
            },
            "books": books,
            "schedules": schedules,
        }

    def _normalize_book(self, book: dict, index: int) -> dict:
        protagonist = self._resolve_protagonist_name(book.get("protagonist"), book.get("story_background", "童话世界"))
        main_characters = self._normalize_characters(book.get("main_characters") or [], protagonist, index)
        normalized = {**book}
        normalized["protagonist"] = protagonist
        normalized["main_characters"] = main_characters

        story_idea = str(book.get("story_idea_final") or "")
        story_idea = story_idea.replace("小主角", protagonist).replace("主人公", protagonist)
        normalized["story_idea_final"] = story_idea
        return normalized

    def _normalize_characters(self, characters: list, protagonist: str, index: int) -> list[dict]:
        if not characters:
            return self._character_descriptions(protagonist, index)

        normalized = []
        for idx, item in enumerate(characters):
            if isinstance(item, str):
                name = protagonist if idx == 0 else item
                normalized.append(
                    {
                        "name": name,
                        "role": "主人公" if idx == 0 else "主要角色",
                        "appearance": "请补充稳定的外观描述。",
                    }
                )
            else:
                name = item.get("name") or (protagonist if idx == 0 else f"角色{idx + 1}")
                if name in {"小主角", "主人公", "主角"} and idx == 0:
                    name = protagonist
                normalized.append(
                    {
                        "name": name,
                        "role": item.get("role") or ("主人公" if idx == 0 else "主要角色"),
                        "appearance": item.get("appearance") or "请补充稳定的外观描述。",
                    }
                )

        if normalized and normalized[0]["name"] in {"小主角", "主人公", "主角"}:
            normalized[0]["name"] = protagonist
        return normalized

    def _resolve_protagonist_name(self, raw_name: str | None, theme: str) -> str:
        cleaned = (raw_name or "").strip()
        if cleaned and cleaned not in {"小主角", "主人公", "主角"}:
            return cleaned

        theme_text = theme or ""
        if "公主" in theme_text:
            return "露娜公主"
        if "动物" in theme_text:
            return "米米"
        if "科幻" in theme_text:
            return "星遥"
        return "艾拉"

    def _extract_book_count(self, message: str) -> int:
        match = re.search(r"(\d+)\s*[册本]", message)
        if match:
            return max(1, int(match.group(1)))
        return 8

    def _extract_subject(self, message: str) -> str:
        lowered = message.strip()
        if "公主" in lowered:
            return "公主冒险"
        if "动物" in lowered:
            return "动物友谊"
        if "科幻" in lowered:
            return "儿童科幻"
        return "童话成长"

    def _character_descriptions(self, protagonist: str, index: int) -> list[dict]:
        partner_pool = [
            {
                "name": "米拉小鹿",
                "role": "森林向导",
                "appearance": "浅金色短毛，小巧鹿角像月牙，脖子上系着松果铃铛，眼睛圆润明亮，动作轻快。",
            },
            {
                "name": "奥利猫头鹰",
                "role": "发明伙伴",
                "appearance": "灰棕色羽毛，圆圆的大眼镜，背着装满工具的迷你皮包，翅膀尖端有银色羽纹。",
            },
            {
                "name": "诺诺小龙",
                "role": "胆小守护者",
                "appearance": "薄荷绿色鳞片，短短的尾巴末端像小火苗，头顶有两只软软小角，表情容易害羞。",
            },
            {
                "name": "可可兔子",
                "role": "宫廷画师",
                "appearance": "奶白色长耳朵，穿围裙和颜料小包，耳尖有浅粉色，怀里总抱着画板。",
            },
        ]
        partner = partner_pool[index % len(partner_pool)]
        return [
            {
                "name": protagonist,
                "role": "主人公",
                "appearance": "金棕色长卷发，佩戴星月小王冠，穿层叠裙摆礼服，眼神好奇坚定，整体气质温暖又勇敢。",
            },
            partner,
        ]

    def _book_suffix(self, theme: str, index: int) -> str:
        suffixes = ["星光花园", "月亮舞会", "彩虹城堡", "秘密图书馆", "勇气王冠", "晨雾湖泊", "魔法剧场", "银铃山谷"]
        return suffixes[index % len(suffixes)] if "公主" in theme or "童话" in theme else f"冒险篇 {index + 1}"
