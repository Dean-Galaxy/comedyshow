from __future__ import annotations

from datetime import datetime, date
import os
import json
import re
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


TOPHUB_SOURCES = [
    "知乎热榜",
    "澎湃热榜",
    "今日头条头条热榜",
    "36氪24小时热榜",
    "虎嗅网热文",
    "微博热搜榜",
]

TOPHUB_FIXED_MAP = {
    "知乎热榜": "mproPpoq6O",
    "澎湃热榜": "wWmoO5Rd4E",
    "今日头条头条热榜": "x9ozB4KoXb",
    "36氪24小时热榜": "Q1Vd5Ko85R",
    "虎嗅网热文": "5VaobgvAj1",
    "微博热搜榜": "KqndgxeLl9",
}

TOPHUB_NODE_ID_MAP = {
    "知乎热榜": "6",
    "澎湃热榜": "51",
    "今日头条头条热榜": "3608",
    "36氪24小时热榜": "11",
    "虎嗅网热文": "32",
    "微博热搜榜": "1",
}


def get_lookback_hours(now: datetime | None = None) -> int:
    if now is None:
        now = datetime.utcnow()
    weekday = now.weekday()  # Monday=0
    if weekday == 0:
        return 72
    return 48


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


def _brightdata_request(
    url: str,
    method: str = "GET",
    body: str | None = None,
    headers: dict | None = None,
    response_format: str = "raw",
) -> str:
    api_key = os.getenv("BRIGHTDATA_API_KEY", "")
    zone = os.getenv("BRIGHTDATA_ZONE", "")
    if not api_key or not zone:
        return ""
    payload: dict = {"zone": zone, "url": url, "format": response_format}
    if method and method.upper() != "GET":
        payload["method"] = method.upper()
    if body:
        payload["body"] = body
    if headers:
        payload["headers"] = headers
    try:
        response = requests.post(
            "https://api.brightdata.com/request",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30,
        )
        if response.status_code != 200:
            return ""
        return response.text or ""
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
            raw_html = _brightdata_request(url, response_format="raw")
            if raw_html:
                html = raw_html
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


def _get_tophub_source_map() -> dict:
    html = _fetch_html_via_brightdata("https://tophub.today/").get("html", "")
    if not html:
        return dict(TOPHUB_FIXED_MAP)
    soup = BeautifulSoup(html, "html.parser")
    source_map = {}
    for card in soup.select(".zb-kc"):
        title = card.find(class_="zb-kc-Cb")
        anchor = card.find("a", href=True)
        if not title or not anchor:
            continue
        name = title.get_text(strip=True)
        href = anchor["href"]
        if name and href.startswith("/n/"):
            source_map[name] = href.split("/n/", 1)[-1]
    for key, value in TOPHUB_FIXED_MAP.items():
        source_map.setdefault(key, value)
    return source_map


def _get_tophub_node_id(node_hash: str, source_name: str) -> str:
    if source_name in TOPHUB_NODE_ID_MAP:
        return TOPHUB_NODE_ID_MAP[source_name]
    if not node_hash:
        return ""
    html = _fetch_html_via_brightdata(f"https://tophub.today/n/{node_hash}").get(
        "html", ""
    )
    if not html:
        return ""
    match = re.search(r'window.nodeId\\s*=\\s*\"(\\d+)\"', html)
    return match.group(1) if match else ""


def _get_tophub_latest_snapshot(node_id: str) -> str:
    if not node_id:
        return ""
    today = date.today().isoformat()
    body = f"nodeid={node_id}&date={today}"
    text = _brightdata_request(
        "https://tophub.today/node-snapshot-list",
        method="POST",
        body=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if not text:
        return ""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return ""
    snapshots = data.get("data", {}).get("snapshots", {})
    for hour in sorted(snapshots.keys(), reverse=True):
        if snapshots[hour]:
            return str(snapshots[hour][-1]["id"])
    return ""


def _get_tophub_snapshot_items(snapshot_id: str) -> list:
    if not snapshot_id:
        return []
    body = f"snapshot_id={snapshot_id}"
    text = _brightdata_request(
        "https://tophub.today/node-snapshot-items",
        method="POST",
        body=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    return data.get("data", {}).get("items", [])


def _fetch_tophub_top_items(source_name: str, source_map: dict) -> list:
    node_hash = source_map.get(source_name)
    if not node_hash:
        return []
    node_id = _get_tophub_node_id(node_hash, source_name)
    snapshot_id = _get_tophub_latest_snapshot(node_id)
    items = _get_tophub_snapshot_items(snapshot_id)
    results = []
    today = date.today().isoformat()
    for item in items[:5]:
        title = item.get("title", "")
        link = item.get("url", "")
        summary = item.get("description", "")
        time_label = item.get("time", "")
        published = f"{today} {time_label}".strip()
        results.append(
            {
                "title": title,
                "link": link,
                "summary": summary,
                "published": published,
            }
        )
    return results


def _fetch_json_via_brightdata(url: str) -> dict | list | None:
    text = _brightdata_request(url, response_format="raw")
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _fallback_zhihu_hot() -> list:
    url = "https://www.zhihu.com/api/v3/feed/topstory/hot-lists/total?limit=5&desktop=true"
    data = _fetch_json_via_brightdata(url) or {}
    items = []
    for entry in data.get("data", []):
        target = entry.get("target", {})
        title = target.get("title") or entry.get("title") or ""
        link = target.get("url") or target.get("url_token") or ""
        if link and link.startswith("http") is False and target.get("id"):
            link = f"https://www.zhihu.com/question/{target['id']}"
        summary = target.get("excerpt") or ""
        items.append({"title": title, "link": link, "summary": summary, "published": ""})
    return items[:5]


def _fallback_weibo_hot() -> list:
    url = "https://weibo.com/ajax/side/hotSearch"
    data = _fetch_json_via_brightdata(url) or {}
    items = []
    for entry in data.get("data", {}).get("realtime", []):
        title = entry.get("word") or ""
        if not title:
            continue
        link = f"https://s.weibo.com/weibo?q={requests.utils.quote(title)}"
        summary = entry.get("note") or ""
        items.append({"title": title, "link": link, "summary": summary, "published": ""})
    return items[:5]


def _fallback_toutiao_hot() -> list:
    url = "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc"
    data = _fetch_json_via_brightdata(url) or {}
    items = []
    for entry in data.get("data", []):
        title = entry.get("Title") or entry.get("title") or ""
        link = entry.get("Url") or entry.get("url") or ""
        summary = entry.get("Desc") or entry.get("desc") or ""
        items.append({"title": title, "link": link, "summary": summary, "published": ""})
    return items[:5]


def _extract_next_data_items(data: object) -> list:
    results = []
    if isinstance(data, dict):
        if "title" in data and ("id" in data or "itemId" in data or "route" in data):
            results.append(data)
        for value in data.values():
            results.extend(_extract_next_data_items(value))
    elif isinstance(data, list):
        for value in data:
            results.extend(_extract_next_data_items(value))
    return results


def _fallback_36kr_hot() -> list:
    html = _fetch_html_via_brightdata("https://36kr.com/hot-list").get("html", "")
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script:
        return []
    try:
        data = json.loads(script.text)
    except json.JSONDecodeError:
        return []
    candidates = _extract_next_data_items(data)
    items = []
    for entry in candidates:
        title = entry.get("title") or entry.get("name") or ""
        route = entry.get("route") or entry.get("link") or ""
        item_id = entry.get("id") or entry.get("itemId")
        link = ""
        if route and isinstance(route, str):
            link = route if route.startswith("http") else f"https://36kr.com{route}"
        elif item_id:
            link = f"https://36kr.com/p/{item_id}"
        if title and link:
            items.append({"title": title, "link": link, "summary": "", "published": ""})
        if len(items) >= 5:
            break
    return items[:5]


def _fallback_huxiu_hot() -> list:
    html = _fetch_html_via_brightdata("https://www.huxiu.com/channel/105.html").get(
        "html", ""
    )
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for anchor in soup.select("a"):
        href = anchor.get("href") or ""
        title = anchor.get_text(strip=True)
        if "/article/" in href and title:
            link = href if href.startswith("http") else f"https://www.huxiu.com{href}"
            items.append({"title": title, "link": link, "summary": "", "published": ""})
        if len(items) >= 5:
            break
    return items[:5]


def _fallback_thepaper_hot() -> list:
    html = _fetch_html_via_brightdata("https://www.thepaper.cn/").get("html", "")
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for anchor in soup.select("a[href*='newsDetail_forward_']"):
        title = anchor.get_text(strip=True)
        href = anchor.get("href") or ""
        if not title or not href:
            continue
        link = href if href.startswith("http") else f"https://www.thepaper.cn/{href.lstrip('/')}"
        items.append({"title": title, "link": link, "summary": "", "published": ""})
        if len(items) >= 5:
            break
    return items[:5]


TOPHUB_FALLBACK_MAP = {
    "知乎热榜": _fallback_zhihu_hot,
    "澎湃热榜": _fallback_thepaper_hot,
    "今日头条头条热榜": _fallback_toutiao_hot,
    "36氪24小时热榜": _fallback_36kr_hot,
    "虎嗅网热文": _fallback_huxiu_hot,
    "微博热搜榜": _fallback_weibo_hot,
}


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


def _process_entry(category: str, entry: dict, source_mode: str) -> dict:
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
        "source_mode": source_mode,
    }


def fetch_news_batch() -> Tuple[List[dict], List[str]]:
    results: List[dict] = []
    errors: List[str] = []
    max_workers = int(os.getenv("FETCH_MAX_WORKERS", "4") or 4)
    max_workers = max(1, min(max_workers, 12))
    task_timeout = int(os.getenv("FETCH_TASK_TIMEOUT", "30") or 30)

    source_map = _get_tophub_source_map()
    tasks = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for source_name in TOPHUB_SOURCES:
            entries = _fetch_tophub_top_items(source_name, source_map)
            source_mode = "tophub"
            if not entries:
                fallback = TOPHUB_FALLBACK_MAP.get(source_name)
                if fallback:
                    entries = fallback()
                    source_mode = "fallback" if entries else "fallback-empty"
            if not entries:
                errors.append(f"{source_name}: empty list")
                continue
            for entry in entries[:5]:
                tasks.append(executor.submit(_process_entry, source_name, entry, source_mode))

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
