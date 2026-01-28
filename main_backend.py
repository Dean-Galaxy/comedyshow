import json
from datetime import datetime, timezone

from ai_engine import generate_jokes_from_cache, translate_news_to_cache
from news_fetcher import fetch_news_batch
from safety_check import check_tragedy_keywords


def run_pipeline() -> dict:
    news, fetch_errors = fetch_news_batch()
    safe_news = []
    tragedy_news = []

    for item in news:
        if check_tragedy_keywords(item):
            tragedy_news.append(item)
        else:
            safe_news.append(item)

    cache_path = "translated_news.json"
    translate_news_to_cache(safe_news, cache_path)
    jokes = generate_jokes_from_cache(cache_path)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "fetch_errors": fetch_errors,
        "safe_news": safe_news,
        "tragedy_news": tragedy_news,
        "jokes": jokes,
    }


def main() -> None:
    data = run_pipeline()
    with open("daily_content.json", "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    print("Saved daily_content.json")


if __name__ == "__main__":
    main()
