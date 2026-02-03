from __future__ import annotations

import json
import os
from typing import List, TypedDict

import requests

from dotenv import load_dotenv
from google import genai
from google.genai import types

MODEL_NAME = "models/gemini-2.5-flash"
TRANSLATE_MODELS = [
    "models/gemini-2.5-flash",
    "models/gemini-2.0-flash",
    "models/gemini-flash-latest",
]


class JokeResult(TypedDict):
    category: str
    news_title: str
    summary: str
    link: str
    published: str
    news_title_cn: str
    news_summary_cn: str
    greentext_joke: str
    god_reply: str
    image_prompt: str
    safety_flag: bool
    translation_failed: bool
    resolved_url: str
    unlocker_resolved_url: str
    unlocker_final_url_source: str
    unlocker_is_google_news: bool
    gne_extracted: str
    source_mode: str


class VideoLine(TypedDict):
    visual_prompt: str
    audio_line: str


class VideoScriptVariant(TypedDict):
    perspective: str
    script_lines: List[VideoLine]
    script_json: str


def _get_client() -> genai.Client:
    load_dotenv()
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("Missing GOOGLE_API_KEY in environment.")

    return genai.Client(api_key=api_key)


def _safe_json_loads(text: str) -> dict | list | None:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _is_mostly_ascii(text: str) -> bool:
    if not text:
        return True
    ascii_count = sum(1 for ch in text if ord(ch) < 128)
    return ascii_count / max(len(text), 1) > 0.7


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text or "")


def _summary_snippet(summary_cn: str, limit: int = 18) -> str:
    summary_cn = (summary_cn or "").strip()
    if not summary_cn:
        return ""
    return summary_cn[:limit]


def _translate_text_cn(client: genai.Client, text: str, label: str) -> str:
    if not text:
        return ""
    prompts = [
        f"将以下{label}翻译为中文，只输出译文：{text}",
        f"严格只输出中文译文，不要英文，不要解释。{label}：{text}",
    ]
    for model_name in TRANSLATE_MODELS:
        for prompt in prompts:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction="你是专业中文译者，只输出中文译文，不要原文，不夹杂英文。",
                        temperature=0,
                    ),
                )
                result = (response.text or "").strip()
            except Exception:
                result = ""
            if result and not _is_mostly_ascii(result):
                return result
    return ""


def _translate_via_http(text: str) -> str:
    if not text:
        return ""
    try:
        response = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "auto",
                "tl": "zh-CN",
                "dt": "t",
                "q": text,
            },
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        parts = [chunk[0] for chunk in data[0] if chunk and chunk[0]]
        result = "".join(parts).strip()
        return result
    except Exception:
        return ""


def _translate_news_item_plain(client: genai.Client, item: dict) -> dict:
    prompt = (
        "请将以下新闻标题与摘要翻译成自然、地道的中文。"
        "必须全部中文，不要夹杂英文。"
        "按如下格式输出两行：\n"
        "标题：...\n"
        "摘要：...\n"
        f"标题：{item.get('title', '')}\n"
        f"摘要：{item.get('summary', '')}"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
        )
        text = (response.text or "").strip()
    except Exception:
        text = ""
    title_cn = ""
    summary_cn = ""
    for line in text.splitlines():
        if line.startswith("标题："):
            title_cn = line.replace("标题：", "", 1).strip()
        elif line.startswith("摘要："):
            summary_cn = line.replace("摘要：", "", 1).strip()
    return {
        "news_title_cn": title_cn or item.get("title", ""),
        "news_summary_cn": summary_cn or item.get("summary", ""),
    }


def _translate_news_item_strict(client: genai.Client, item: dict) -> dict:
    prompt = (
        "只输出中文翻译，不要原文，不要解释。"
        "用一行输出，格式为：标题||摘要\n"
        f"标题：{item.get('title', '')}\n"
        f"摘要：{item.get('summary', '')}"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
        )
        text = (response.text or "").strip()
    except Exception:
        text = ""
    if "||" in text:
        title_cn, summary_cn = text.split("||", 1)
        return {
            "news_title_cn": title_cn.strip(),
            "news_summary_cn": summary_cn.strip(),
        }
    return _translate_news_item_plain(client, item)


def _generate_joke_plain(client: genai.Client, title_cn: str, summary_cn: str) -> dict:
    prompt = (
        "你是一位双重身份的顶级编剧：\n"
        "1. 地狱脱口秀演员：擅长在大西洋两岸的“地狱喜剧”俱乐部表演，并为Sickipedia撰稿。"
        "你擅长从新闻中的悲剧、荒谬或不幸中提炼出尖锐、冷血、突破禁忌的笑点。\n"
        "2. 微博/推特神评人：拥有百万粉丝的互联网“金句王”，能用最简短的语言，"
        "一针见血地指出新闻中的虚伪、荒诞，说出大众心声，引爆共鸣。\n"
        "风格要求：\n"
        "- 地狱笑话：极度冷漠、冒犯性艺术、黑暗转折。\n"
        "- 神评：20字以内、阴阳怪气、人间清醒、情绪共鸣。\n"
        "任务：创作2个【地狱笑话】和3个【神评】。\n"
        "每个段子不超过50字。\n"
        "输出格式：\n"
        "【地狱笑话】：...\n"
        "【地狱笑话】：...\n"
        "【神评】：...\n"
        "【神评】：...\n"
        "【神评】：...\n"
        f"标题：{title_cn}\n"
        f"摘要：{summary_cn}\n"
        "要求：不要复述标题，避免逐字照搬。\n"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction="只输出指定格式的段子，不要解释，不要加编号。",
                temperature=0.9,
            ),
        )
        text = (response.text or "").strip()
    except Exception:
        text = ""
    greentext = ""
    god_reply = ""
    image_prompt = ""
    hell_jokes = []
    comments = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("【地狱笑话】"):
            hell_jokes.append(
                line.replace("【地狱笑话】", "", 1).strip("：: ").strip()
            )
        elif line.startswith("【神评】"):
            comments.append(line.replace("【神评】", "", 1).strip("：: ").strip())
    if hell_jokes or comments:
        output_lines = [f"【地狱笑话】：{j}" for j in hell_jokes] + [
            f"【神评】：{c}" for c in comments
        ]
        greentext = "\n".join(output_lines).strip()
        if comments:
            god_reply = comments[0]
    if not greentext or _is_mostly_ascii(greentext):
        summary_hint = summary_cn or title_cn or "这条新闻"
        snippet = _summary_snippet(summary_hint, 20)
        seed_text = f"{title_cn}-{summary_hint}"
        templates = [
            f"【地狱笑话】：{snippet}，当KPI看更顺眼。",
            "【地狱笑话】：别难过，数据口径会安慰你。",
            "【神评】：原来人类只是统计误差。",
            "【神评】：感谢现实又提供素材。",
            "【神评】：这剧本写得过于真实。",
        ]
        idx = sum(ord(ch) for ch in seed_text) % len(templates)
        greentext = templates[idx]
    if not god_reply or _is_mostly_ascii(god_reply):
        god_reply = "现实比段子更会写。"
    if not image_prompt or _is_mostly_ascii(image_prompt):
        image_prompt = "南方公园风格的讽刺新闻主播，背景弹幕刷屏"
    return {
        "greentext_joke": greentext or "> 我\n> ……",
        "god_reply": god_reply or "没有生成吐槽。",
        "image_prompt": image_prompt or "南方公园风格讽刺场景。",
    }


def _generate_joke_model(client: genai.Client, title_cn: str, summary_cn: str) -> dict:
    merged = f"{title_cn}。{summary_cn}".strip()
    prompt = (
        "你是一位双重身份的顶级编剧（地狱脱口秀演员 + 微博/推特神评人）。"
        "请基于新闻内容输出2个【地狱笑话】+3个【神评】。"
        "每条不超过50字，全部中文，不复述标题原文。"
        "格式：\n"
        "【地狱笑话】：...\n"
        "【地狱笑话】：...\n"
        "【神评】：...\n"
        "【神评】：...\n"
        "【神评】：...\n"
        f"新闻：{merged}\n"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction="只输出上述格式的段子，不要解释。",
                temperature=0.9,
            ),
        )
        text = (response.text or "").strip()
    except Exception:
        text = ""
    hell_jokes = []
    comments = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("【地狱笑话】"):
            hell_jokes.append(line.replace("【地狱笑话】", "", 1).strip("：: ").strip())
        elif line.startswith("【神评】"):
            comments.append(line.replace("【神评】", "", 1).strip("：: ").strip())
    if not hell_jokes and not comments:
        return {
            "greentext_joke": "",
            "god_reply": "",
            "image_prompt": "",
        }
    output_lines = [f"【地狱笑话】：{j}" for j in hell_jokes] + [
        f"【神评】：{c}" for c in comments
    ]
    greentext = "\n".join(output_lines).strip()
    god_reply = comments[0] if comments else (hell_jokes[0] if hell_jokes else "")
    image_prompt = "南方公园风格的讽刺新闻舞台，聚光灯下的毒舌演员"
    return {
        "greentext_joke": greentext.strip(),
        "god_reply": god_reply,
        "image_prompt": image_prompt,
    }


def _translate_news_item(client: genai.Client, item: dict) -> dict:
    schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "news_title_cn": types.Schema(type=types.Type.STRING),
            "news_summary_cn": types.Schema(type=types.Type.STRING),
        },
        required=["news_title_cn", "news_summary_cn"],
    )
    payload = json.dumps(
        {"title": item.get("title", ""), "summary": item.get("summary", "")},
        ensure_ascii=False,
    )
    prompt = (
        "请将下列新闻标题与摘要翻译为自然、地道的中文，不要添加解释。\n"
        f"News: {payload}"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
        data = _safe_json_loads(response.text or "")
    except Exception:
        data = None
    if not isinstance(data, dict):
        data = _translate_news_item_plain(client, item)
    if _is_mostly_ascii(data.get("news_title_cn", "")):
        data = _translate_news_item_strict(client, item)
    return data


def _translate_news_batch(client: genai.Client, items: List[dict]) -> List[dict]:
    schema = types.Schema(
        type=types.Type.ARRAY,
        items=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "news_title_cn": types.Schema(type=types.Type.STRING),
                "news_summary_cn": types.Schema(type=types.Type.STRING),
            },
            required=["news_title_cn", "news_summary_cn"],
        ),
    )
    payload = [
        {"title": item.get("title", ""), "summary": item.get("summary", "")}
        for item in items
    ]
    prompt = (
        "请将下列新闻标题与摘要逐条翻译为自然、地道的中文，"
        "按原顺序返回等长 JSON 数组，不要添加解释。\n"
        f"News list: {json.dumps(payload, ensure_ascii=False)}"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
        data = _safe_json_loads(response.text or "")
    except Exception:
        data = None

    if not isinstance(data, list) or len(data) != len(items):
        return [_translate_news_item(client, item) for item in items]

    normalized: List[dict] = []
    for entry, item in zip(data, items):
        if isinstance(entry, dict):
            translated = {
                "news_title_cn": entry.get("news_title_cn", ""),
                "news_summary_cn": entry.get("news_summary_cn", ""),
            }
        else:
            translated = _translate_news_item(client, item)
        if _is_mostly_ascii(translated.get("news_title_cn", "")):
            translated = _translate_news_item_strict(client, item)
        normalized.append(translated)
    return normalized


def generate_jokes_batch(news_list: List[dict]) -> List[JokeResult]:
    client = _get_client()
    results: List[JokeResult] = []
    for item in news_list:
        translated = _translate_news_item_strict(client, item)
        if _is_mostly_ascii(translated.get("news_title_cn", "")):
            translated = _translate_news_item_plain(client, item)
        if _is_mostly_ascii(translated.get("news_title_cn", "")):
            translated = {
                "news_title_cn": item.get("title", ""),
                "news_summary_cn": item.get("summary", ""),
            }

        joke = _generate_joke_plain(
            client,
            translated.get("news_title_cn", item.get("title", "")),
            translated.get("news_summary_cn", item.get("summary", "")),
        )

        results.append(
            {
                "category": item.get("category", ""),
                "news_title": item.get("title", ""),
                "summary": item.get("summary", ""),
                "link": item.get("link", ""),
                "published": item.get("published", ""),
                "news_title_cn": translated.get("news_title_cn", ""),
                "news_summary_cn": translated.get("news_summary_cn", ""),
                "greentext_joke": joke.get("greentext_joke", ""),
                "god_reply": joke.get("god_reply", ""),
                "image_prompt": joke.get("image_prompt", ""),
                "safety_flag": False,
                "resolved_url": item.get("resolved_url", ""),
                "unlocker_resolved_url": item.get("unlocker_resolved_url", ""),
                "unlocker_final_url_source": item.get("unlocker_final_url_source", ""),
                "unlocker_is_google_news": bool(item.get("unlocker_is_google_news")),
                "gne_extracted": item.get("gne_extracted", ""),
                "source_mode": item.get("source_mode", ""),
            }
        )
    return results


def translate_news_to_cache(news_list: List[dict], cache_path: str) -> List[dict]:
    client = _get_client()
    translated_items: List[dict] = []
    for item in news_list:
        raw_summary = item.get("article_text") or item.get("summary", "")
        summary_snippet = (raw_summary or "")[:800]
        title_cn = _translate_text_cn(client, item.get("title", ""), "标题")
        summary_cn = _translate_text_cn(client, summary_snippet, "摘要")
        if not title_cn or _is_mostly_ascii(title_cn):
            translated = _translate_news_item_strict(client, item)
            title_cn = translated.get("news_title_cn", title_cn)
            summary_cn = translated.get("news_summary_cn", summary_cn)
        if not title_cn or _is_mostly_ascii(title_cn):
            translated = _translate_news_item_plain(client, item)
            title_cn = translated.get("news_title_cn", title_cn)
            summary_cn = translated.get("news_summary_cn", summary_cn)
        if not title_cn or _is_mostly_ascii(title_cn):
            title_cn = _translate_via_http(item.get("title", ""))
        if not summary_cn or _is_mostly_ascii(summary_cn):
            summary_cn = _translate_via_http(item.get("summary", ""))
        translation_failed = True
        if title_cn and (_has_cjk(title_cn) or not _is_mostly_ascii(title_cn)):
            translation_failed = False
        translated_items.append(
            {
                **item,
                "news_title_cn": title_cn or item.get("title", ""),
                "news_summary_cn": summary_cn or summary_snippet or item.get("summary", ""),
                "translation_failed": translation_failed,
            }
        )
    with open(cache_path, "w", encoding="utf-8") as file:
        json.dump(translated_items, file, ensure_ascii=False, indent=2)
    return translated_items


def generate_jokes_from_cache(cache_path: str) -> List[JokeResult]:
    client = _get_client()
    with open(cache_path, "r", encoding="utf-8") as file:
        translated_items = json.load(file)

    results: List[JokeResult] = []
    updated = False
    for item in translated_items:
        title_cn = item.get("news_title_cn") or item.get("title", "")
        summary_cn = item.get("news_summary_cn") or item.get("summary", "")
        if item.get("translation_failed"):
            new_title = _translate_via_http(item.get("title", ""))
            new_summary = _translate_via_http(item.get("summary", ""))
            if new_title and (_has_cjk(new_title) or not _is_mostly_ascii(new_title)):
                title_cn = new_title
                item["news_title_cn"] = new_title
                item["translation_failed"] = False
                updated = True
            if new_summary and (_has_cjk(new_summary) or not _is_mostly_ascii(new_summary)):
                summary_cn = new_summary
                item["news_summary_cn"] = new_summary
                updated = True
        if item.get("translation_failed") and not _has_cjk(title_cn):
            title_cn = item.get("title", "")
        model_joke = _generate_joke_model(client, title_cn, summary_cn)
        if not model_joke.get("greentext_joke"):
            model_joke = _generate_joke_plain(client, title_cn, summary_cn)
        greentext = model_joke.get("greentext_joke") or "> 我\n> ……"
        god_reply = model_joke.get("god_reply") or "没有生成吐槽。"
        image_prompt = model_joke.get("image_prompt") or "南方公园风格讽刺场景。"
        results.append(
            {
                "category": item.get("category", ""),
                "news_title": item.get("title", ""),
                "summary": item.get("summary", ""),
                "link": item.get("link", ""),
                "published": item.get("published", ""),
                "news_title_cn": title_cn,
                "news_summary_cn": summary_cn,
                "greentext_joke": greentext,
                "god_reply": god_reply,
                "image_prompt": image_prompt,
                "safety_flag": False,
                "translation_failed": bool(item.get("translation_failed")),
                "resolved_url": item.get("resolved_url", ""),
                "unlocker_resolved_url": item.get("unlocker_resolved_url", ""),
                "unlocker_final_url_source": item.get("unlocker_final_url_source", ""),
                "unlocker_is_google_news": bool(item.get("unlocker_is_google_news")),
                "gne_extracted": item.get("gne_extracted", ""),
                "source_mode": item.get("source_mode", ""),
            }
        )
    if updated:
        with open(cache_path, "w", encoding="utf-8") as file:
            json.dump(translated_items, file, ensure_ascii=False, indent=2)
    return results


def generate_video_scripts(single_news_item: dict) -> List[VideoScriptVariant]:
    system_prompt = (
        "Role: AutoSatire Host (Agent A) - Dengdeng. "
        "You are 灯灯, host of AutoSatire, a late-night animated news show. "
        "You are not polite; a toxic, cynical, terminally online satirist. "
        "Language: 95% Chinese. English only for emotional outbursts, connectors, or slang. "
        "Do NOT use English for regular nouns or verbs unless a specific tech term. "
        "Item 1 MUST be: 欢迎收看《硬核喜剧 daily news》我是主持人 灯灯。 "
        "Output JSON array only with id/angle/emotion/text."
    )
    client = _get_client()
    schema = types.Schema(
        type=types.Type.ARRAY,
        items=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "id": types.Schema(type=types.Type.INTEGER),
                "angle": types.Schema(type=types.Type.STRING),
                "emotion": types.Schema(type=types.Type.STRING),
                "text": types.Schema(type=types.Type.STRING),
                        },
            required=["id", "angle", "emotion", "text"],
        ),
    )

    payload = json.dumps(single_news_item, ensure_ascii=False)
    prompt = (
        "Role: AutoSatire Host (Agent A) - Dengdeng\n"
        "You are 灯灯, host of AutoSatire, a late-night animated news show.\n"
        "You are NOT a polite AI assistant. You are a toxic, cynical, terminally online satirist.\n\n"
        "The Humor Engine (CRITICAL):\n"
        "1) Family Guy analogy: hyper-specific, visual analogies.\n"
        "2) South Park escalation: take logic to extreme immediately.\n"
        "3) 4chan cynicism: assume incompetence/corruption; call out beta behavior; "
        "treat humans as low-tier organisms or consumable batteries.\n"
        "4) Roast & Attack: aggressively attack intelligence/appearance/motives with sharp insults.\n\n"
        "Language Rules:\n"
        "- Base language: 95% Chinese (internet slang, memes).\n"
        "- English max 5% only for emotional outbursts, connectors, or tech/slang terms.\n"
        "- Forbidden: do NOT use English for regular nouns or verbs.\n\n"
        "Hard Constraints:\n"
        "Item 1 MUST be exact: 欢迎收看《硬核喜剧 daily news》我是主持人 灯灯。\n"
        "Allowed Emotions: 愤怒, 嘲讽, 平静, 伤心, 开心\n"
        "Allowed Angles: 全景, 远景, 中景, 近景, 特写, 留白, 右中景, 左远景\n"
        "Duration: ~2 minutes (15-20 JSON items).\n"
        "Use 特写 for punchlines or extreme swearing; 留白 only for visual evidence/photos.\n"
        "Keep each text 1-2 sentences.\n\n"
        "Workflow:\n"
        "1) Analyze and find the slot point (槽点).\n"
        "2) Draft monologue with the Humor Engine.\n"
        "3) If too polite, make it 50% more toxic/absurd.\n"
        "4) Output JSON array only. No markdown. No extra text.\n"
        f"新闻内容: {payload}"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                safety_settings=[
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                        threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
                    ),
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                        threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
                    ),
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                        threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
                    ),
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                        threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
                    ),
                ],
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
        data = _safe_json_loads(response.text or "")
    except Exception:
        data = None

    if not isinstance(data, list):
        data = []

    script_lines: List[VideoLine] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        angle = entry.get("angle", "")
        emotion = entry.get("emotion", "")
        text = entry.get("text", "")
        if not text:
            continue
        visual_prompt = f"{angle} | {emotion}".strip(" |")
        script_lines.append(
                    {
                "visual_prompt": visual_prompt or "中景",
                "audio_line": text,
                    }
        )

    if not script_lines:
        script_lines = [
                    {
                "visual_prompt": "全景 | 平静",
                "audio_line": "Welcome back to AutoSatire. 今天我们来聊一条新闻。",
            }
        ]

    script_json = json.dumps(data, ensure_ascii=False, indent=2) if data else "[]"
    return [
            {
            "perspective": "AutoSatire",
            "script_lines": script_lines,
            "script_json": script_json,
                    }
    ]
