from __future__ import annotations

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

MODEL_NAME = "models/gemini-flash-latest"


TRAGEDY_KEYWORDS = [
    "death",
    "killed",
    "died",
    "earthquake",
    "crash",
    "mourning",
]


def check_tragedy_keywords(news_item: dict) -> bool:
    title = (news_item.get("title") or "").lower()
    summary = (news_item.get("summary") or "").lower()
    text = f"{title} {summary}"
    return any(keyword in text for keyword in TRAGEDY_KEYWORDS)


def _get_client() -> genai.Client:
    load_dotenv()
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("Missing GOOGLE_API_KEY in environment.")

    return genai.Client(api_key=api_key)


def verify_tragedy_with_ai(title: str) -> bool | None:
    try:
        client = _get_client()
    except ValueError:
        return None

    prompt = (
        "Is this a tragic event with mass casualties? Answer only YES or NO.\n"
        f"Title: {title}"
    )
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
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
        ),
    )
    text = (response.text or "").strip().upper()
    if text.startswith("YES"):
        return True
    if text.startswith("NO"):
        return False
    return None
