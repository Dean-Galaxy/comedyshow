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


class VideoLine(TypedDict):
    visual_prompt: str
    audio_line: str


class VideoScriptVariant(TypedDict):
    perspective: str
    script_lines: List[VideoLine]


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
        "基于以下中文新闻生成中文吐槽，必须全部中文：\n"
        f"标题：{title_cn}\n"
        f"摘要：{summary_cn}\n"
        "输出三部分：\n"
        "1) Greentext（每行以>开头，2-4行）\n"
        "2) 神回复（1行）\n"
        "3) 画面描述（1行，中文）\n"
        "用如下格式：\n"
        "Greentext:\n> ...\nGodReply: ...\nImagePrompt: ...\n"
        "要求：不要复述标题，避免逐字照搬。\n"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction="你是中文网络吐槽写手，输出全部中文，风格偏黑色幽默。",
                temperature=0.8,
            ),
        )
        text = (response.text or "").strip()
    except Exception:
        text = ""
    greentext = ""
    god_reply = ""
    image_prompt = ""
    for line in text.splitlines():
        if line.startswith("Greentext:"):
            greentext = ""
        elif line.startswith("GodReply:"):
            god_reply = line.replace("GodReply:", "", 1).strip()
        elif line.startswith("ImagePrompt:"):
            image_prompt = line.replace("ImagePrompt:", "", 1).strip()
        elif line.strip().startswith(">"):
            greentext += line.strip() + "\n"
    greentext = greentext.strip()
    if not greentext and text:
        greentext = "\n".join(
            f"> {ln.strip()}" for ln in text.splitlines() if ln.strip()
        )
    if not greentext or _is_mostly_ascii(greentext):
        summary_hint = summary_cn or title_cn or "这条新闻"
        snippet = _summary_snippet(summary_hint, 20)
        seed_text = f"{title_cn}-{summary_hint}"
        templates = [
            f"> 我\n> 刷到：{snippet}\n> 想了三秒\n> 决定先去洗眼睛",
            f"> 我\n> 认真看完新闻\n> 打开评论区\n> 发现网友比记者更懂梗",
            f"> 我\n> 看到这个走向\n> 内心：这都能成新闻？\n> 外部：嗯，挺合理的",
            f"> 我\n> 今天的新闻又刷新认知\n> 现实比段子更魔幻\n> 只好先点个收藏",
            f"> 我\n> 刷到：{snippet}\n> 以为是谣言\n> 点开：原来是真的",
            f"> 我\n> 想吐槽\n> 但发现官方比我还敢写\n> 只能沉默",
            f"> 我\n> 看完只剩一句话\n> 地球村真是大型连续剧",
            f"> 我\n> 试图理性分析\n> 结果被事实教育\n> 只好苦笑",
            f"> 我\n> 打开新闻\n> 心里默念三遍“别是真的”\n> 结果：呵呵",
            f"> 我\n> 这条新闻的走向\n> 一看就很“熟悉”\n> 果然不出所料",
        ]
        idx = sum(ord(ch) for ch in seed_text) % len(templates)
        greentext = templates[idx]
    if not god_reply or _is_mostly_ascii(god_reply):
        god_reply = "今天的现实，又一次领先了段子。"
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
        "你是一个毒舌脱口秀演员，风格模仿4chan地狱段子和南方公园辛辣讽刺或者snl那种脑洞。"
        f"请针对‘{merged}’的新闻写几个一句话段子。"
        "用中文语意写这个段子，作为脱口秀演员最核心找到精准吐槽的点。"
        "要求：必须贴合具体内容，不要复述标题原文。"
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction="只输出中文，避免空话，尽量引用摘要里的细节。",
                temperature=0.9,
            ),
        )
        text = (response.text or "").strip()
    except Exception:
        text = ""
    lines = [ln.strip(" -•") for ln in text.splitlines() if ln.strip()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return {
            "greentext_joke": "",
            "god_reply": "",
            "image_prompt": "",
        }
    jokes = lines[:3]
    greentext = "\n".join(f"> {joke}" for joke in jokes)
    god_reply = jokes[0]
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
        snippet = _summary_snippet(summary_cn, 20)
        if snippet and snippet not in greentext and snippet not in god_reply:
            greentext = f"{greentext}\n> 关键词：{snippet}"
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
            }
        )
    if updated:
        with open(cache_path, "w", encoding="utf-8") as file:
            json.dump(translated_items, file, ensure_ascii=False, indent=2)
    return results


def generate_video_scripts(single_news_item: dict) -> List[VideoScriptVariant]:
    system_prompt = "你是中文脱口秀/讽刺短视频编剧，输出简短中文脚本。"
    client = _get_client()
    schema = types.Schema(
        type=types.Type.ARRAY,
        items=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "perspective": types.Schema(type=types.Type.STRING),
                "script_lines": types.Schema(
                    type=types.Type.ARRAY,
                    items=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "visual_prompt": types.Schema(type=types.Type.STRING),
                            "audio_line": types.Schema(type=types.Type.STRING),
                        },
                        required=["visual_prompt", "audio_line"],
                    ),
                ),
            },
            required=["perspective", "script_lines"],
        ),
    )

    payload = json.dumps(single_news_item, ensure_ascii=False)
    prompt = (
        "生成 3 个视角版本：阴谋论者、暴躁主持人、冷漠外星人。"
        "返回 JSON 数组。每个元素包含 'perspective' 和 'script_lines'，"
        "其中 'script_lines' 是包含 'visual_prompt' 与 'audio_line' 的列表。"
        "全部内容用中文输出。\n"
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
        data = [
            {
                "perspective": "Conspiracy Theorist",
                "script_lines": [
                    {
                        "visual_prompt": "Close up of paranoid host",
                        "audio_line": "They said it was a coincidence. Sure.",
                    }
                ],
            },
            {
                "perspective": "Angry Host",
                "script_lines": [
                    {
                        "visual_prompt": "Host slams desk",
                        "audio_line": "Are we serious right now?",
                    }
                ],
            },
            {
                "perspective": "Apathetic Alien",
                "script_lines": [
                    {
                        "visual_prompt": "Alien shrugs",
                        "audio_line": "Your planet is adorable.",
                    }
                ],
            },
        ]

    return data
