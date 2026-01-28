from __future__ import annotations

from datetime import datetime
import os
from typing import Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import feedparser
from bs4 import BeautifulSoup
import requests
from dotenv import load_dotenv
try:
    from gne import GeneralNewsExtractor
except Exception:  # pragma: no cover - optional dependency fallback
    GeneralNewsExtractor = None
try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - optional dependency fallback
    sync_playwright = None


load_dotenv()
_GNE_EXTRACTOR = GeneralNewsExtractor() if GeneralNewsExtractor else None


CATEGORY_QUERIES = {
    "Entertainment": "Entertainment",
    "World News": "World News",
    "Society": "Society",
    "Technology": "Technology",
    "Automotive": "Automotive",
    "AI": "AI",
    "Science": (
        "Science -AI -\"artificial intelligence\" -automotive -car -vehicle"
    ),
}


def get_lookback_hours(now: datetime | None = None) -> int:
    if now is None:
        now = datetime.utcnow()
    weekday = now.weekday()  # Monday=0
    if weekday == 0:
        return 72
    return 48


def build_rss_urls(hours: int) -> Dict[str, str]:
    urls: Dict[str, str] = {}
    for category, query in CATEGORY_QUERIES.items():
        query = query.replace(" ", "+")
        urls[category] = (
            "https://news.google.com/rss/search"
            f"?q={query}+when:{hours}h&ceid=CN:zh-Hans&hl=zh-CN&gl=CN"
        )
    return urls


def _clean_html(text: str) -> str:
    if not text:
        return ""
    return BeautifulSoup(text, "html.parser").get_text(" ", strip=True)


def _extract_with_gne(html: str) -> str:
    if not html or _GNE_EXTRACTOR is None:
        return ""
    try:
        result = _GNE_EXTRACTOR.extract(html)
        content = (result.get("content") or "").strip()
        return content
    except Exception:
        return ""


def _extract_canonical_url(html: str, fallback: str = "") -> str:
    if not html:
        return fallback
    try:
        soup = BeautifulSoup(html, "html.parser")
        canonical = soup.find("link", rel="canonical")
        if canonical and canonical.get("href"):
            return canonical["href"]
    except Exception:
        return fallback
    return fallback


def _is_google_news_url(url: str) -> bool:
    return "news.google.com" in (url or "")


def _extract_brightdata_html(payload: object) -> str:
    if isinstance(payload, dict):
        for key in ("body", "content", "html", "data", "response_body"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value
        for value in payload.values():
            nested = _extract_brightdata_html(value)
            if nested:
                return nested
    elif isinstance(payload, list):
        for value in payload:
            nested = _extract_brightdata_html(value)
            if nested:
                return nested
    return ""


def _extract_brightdata_url(payload: object) -> str:
    url_keys = {
        "url",
        "final_url",
        "finalUrl",
        "resolved_url",
        "resolvedUrl",
        "real_url",
        "realUrl",
        "redirect_url",
        "redirectUrl",
    }
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key in url_keys and isinstance(value, str) and value.startswith("http"):
                if "api.brightdata.com/request" not in value:
                    return value
        for value in payload.values():
            nested = _extract_brightdata_url(value)
            if nested:
                return nested
    elif isinstance(payload, list):
        for value in payload:
            nested = _extract_brightdata_url(value)
            if nested:
                return nested
    return ""


def _extract_url_from_headers(headers: dict) -> str:
    header_keys = [
        "Location",
        "X-Final-URL",
        "X-Final-Url",
        "X-Bd-Final-Url",
        "X-Bd-Resolved-Url",
    ]
    for key in header_keys:
        value = headers.get(key)
        if isinstance(value, str) and value.startswith("http"):
            return value
    return ""


def _fetch_html_via_brightdata(url: str) -> dict:
    api_key = os.getenv("BRIGHTDATA_API_KEY", "")
    zone = os.getenv("BRIGHTDATA_ZONE", "")
    if not api_key or not zone:
        return {"html": "", "final_url": "", "source": ""}
    try:
        response = requests.post(
            "https://api.brightdata.com/request",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={"zone": zone, "url": url, "format": "json"},
            timeout=20,
        )
        if response.status_code != 200:
            return {"html": "", "final_url": "", "source": ""}
        final_url = ""
        source = ""
        html = ""
        payload = None
        try:
            payload = response.json()
        except Exception:
            payload = None
        if payload is not None:
            html = _extract_brightdata_html(payload)
            final_url = _extract_brightdata_url(payload)
            if final_url:
                source = "json"
        if not final_url:
            header_url = _extract_url_from_headers(response.headers)
            if header_url:
                final_url = header_url
                source = "header"
        if not html:
            raw_response = requests.post(
                "https://api.brightdata.com/request",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={"zone": zone, "url": url, "format": "raw"},
                timeout=20,
            )
            if raw_response.status_code == 200:
                html = raw_response.text or ""
                if not final_url:
                    header_url = _extract_url_from_headers(raw_response.headers)
                    if header_url:
                        final_url = header_url
                        source = "header"
        return {"html": html, "final_url": final_url, "source": source}
    except Exception:
        return {"html": "", "final_url": "", "source": ""}


def _fetch_rendered_html(url: str, headers: dict) -> str:
    if sync_playwright is None:
        return ""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=headers.get("User-Agent", ""),
                extra_http_headers=headers,
                java_script_enabled=True,
            )
            page = context.new_page()
            page.goto(url, wait_until="networkidle", timeout=20000)
            html = page.content()
            context.close()
            browser.close()
            return html or ""
    except Exception:
        return ""


def _resolve_google_news(target_url: str, headers: dict) -> str:
    try:
        response = requests.get(target_url, headers=headers, timeout=12)
        response.raise_for_status()
    except Exception:
        return ""

    # If requests followed redirects to a non-Google URL, trust it.
    if response.url and "news.google.com" not in response.url:
        return response.url

    soup = BeautifulSoup(response.text, "html.parser")
    canonical = soup.find("link", rel="canonical")
    if canonical and canonical.get("href"):
        return canonical["href"]

    refresh = soup.find("meta", attrs={"http-equiv": "refresh"})
    if refresh and refresh.get("content"):
        content = refresh["content"]
        if "url=" in content:
            return content.split("url=", 1)[-1].strip()

    for link in soup.find_all("a"):
        href = link.get("href") or ""
        if href.startswith("https://"):
            return href

    return response.url


def _fetch_article_details(url: str) -> dict:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }
    final_url = url
    if "news.google.com" in url:
        resolved = _resolve_google_news(url, headers)
        if resolved:
            final_url = resolved

    try:
        response = requests.get(final_url, headers=headers, timeout=12)
        response.raise_for_status()
    except Exception:
        return {
            "article_text": "",
            "resolved_url": final_url,
            "unlocker_resolved_url": "",
            "unlocker_final_url_source": "",
            "unlocker_is_google_news": False,
            "gne_extracted": "",
        }
    html = response.text or ""

    # 1) Try GNE for cleaner extraction.
    content = _extract_with_gne(html)
    if content and len(content) >= 200:
        return {
            "article_text": content[:2000].strip(),
            "resolved_url": final_url,
            "unlocker_resolved_url": "",
            "unlocker_final_url_source": "",
            "unlocker_is_google_news": False,
            "gne_extracted": content[:2000].strip(),
        }

    # 1.2) Try Bright Data Unlocker for harder targets.
    bright = _fetch_html_via_brightdata(final_url)
    bright_html = bright.get("html", "")
    bright_final_url = bright.get("final_url", "")
    bright_source = bright.get("source", "")
    if bright_html:
        bright_content = _extract_with_gne(bright_html)
        if bright_content and len(bright_content) >= 200:
            unlocker_url = bright_final_url or _extract_canonical_url(bright_html, final_url)
            return {
                "article_text": bright_content[:2000].strip(),
                "resolved_url": final_url,
                "unlocker_resolved_url": unlocker_url,
                "unlocker_final_url_source": bright_source,
                "unlocker_is_google_news": _is_google_news_url(unlocker_url),
                "gne_extracted": bright_content[:2000].strip(),
            }

    # 1.5) Try headless-rendered HTML when content is empty or too short.
    rendered_html = _fetch_rendered_html(final_url, headers)
    if rendered_html:
        rendered_content = _extract_with_gne(rendered_html)
        if rendered_content and len(rendered_content) >= 200:
            return {
                "article_text": rendered_content[:2000].strip(),
                "resolved_url": final_url,
                "unlocker_resolved_url": "",
                "unlocker_final_url_source": "",
                "unlocker_is_google_news": False,
                "gne_extracted": rendered_content[:2000].strip(),
            }

    # 2) Fallback to simple paragraph joining.
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    text = " ".join(p for p in paragraphs if p)
    fallback_text = text[:2000].strip()
    return {
        "article_text": fallback_text,
        "resolved_url": final_url,
        "unlocker_resolved_url": "",
        "unlocker_final_url_source": "",
        "unlocker_is_google_news": False,
        "gne_extracted": content[:2000].strip() if content else "",
    }


def _fetch_entries(url: str) -> list:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        return feed.entries
    except Exception:
        feed = feedparser.parse(url)
        return feed.entries


def _process_entry(category: str, entry: dict) -> dict:
    link = entry.get("link", "")
    details = _fetch_article_details(link) if link else {}
    article_text = details.get("article_text", "")
    summary = _clean_html(entry.get("summary", ""))
    return {
        "category": category,
        "title": entry.get("title", ""),
        "link": link,
        "published": entry.get("published", ""),
        "summary": summary or article_text[:300],
        "article_text": article_text,
        "resolved_url": details.get("resolved_url", ""),
        "unlocker_resolved_url": details.get("unlocker_resolved_url", ""),
        "unlocker_final_url_source": details.get("unlocker_final_url_source", ""),
        "unlocker_is_google_news": details.get("unlocker_is_google_news", False),
        "gne_extracted": details.get("gne_extracted", ""),
    }


def fetch_news_batch() -> Tuple[List[dict], List[str]]:
    hours = get_lookback_hours()
    urls = build_rss_urls(hours)
    results: List[dict] = []
    errors: List[str] = []
    max_workers = int(os.getenv("FETCH_MAX_WORKERS", "4") or 4)
    max_workers = max(1, min(max_workers, 12))
    task_timeout = int(os.getenv("FETCH_TASK_TIMEOUT", "30") or 30)

    tasks = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for category, url in urls.items():
            try:
                entries = _fetch_entries(url)[:5]
            except Exception as exc:
                errors.append(f"{category}: {exc}")
                continue
            for entry in entries:
                tasks.append(
                    executor.submit(_process_entry, category, entry)
                )

        for future in as_completed(tasks, timeout=task_timeout * max(len(tasks), 1)):
            try:
                item = future.result(timeout=task_timeout)
                if item:
                    results.append(item)
            except Exception as exc:
                errors.append(f"entry: {exc}")
    return results, errors


if __name__ == "__main__":
    news, fetch_errors = fetch_news_batch()
    if fetch_errors:
        print("Errors:")
        for error in fetch_errors:
            print(f"- {error}")
    for item in news:
        print(item)
