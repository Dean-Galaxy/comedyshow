from __future__ import annotations

import json
import streamlit as st

from ai_engine import generate_jokes_from_cache, generate_video_scripts, translate_news_to_cache
from export_utils import render_wechat_html
from news_fetcher import fetch_news_batch
from safety_check import check_tragedy_keywords


CATEGORY_LABELS = {
    "知乎热榜": "知乎热榜",
    "澎湃热榜": "澎湃热榜",
    "今日头条头条热榜": "今日头条",
    "36氪24小时热榜": "36氪",
    "虎嗅网热文": "虎嗅",
    "微博热搜榜": "微博热搜",
}


def _init_state() -> None:
    if "news_data" not in st.session_state:
        st.session_state.news_data = []
    if "tragedy_news" not in st.session_state:
        st.session_state.tragedy_news = []
    if "fetch_stats" not in st.session_state:
        st.session_state.fetch_stats = {"total": 0, "safe": 0, "tragedy": 0}
    if "fetch_errors" not in st.session_state:
        st.session_state.fetch_errors = []
    if "selected_ids" not in st.session_state:
        st.session_state.selected_ids = set()
    if "video_scripts" not in st.session_state:
        st.session_state.video_scripts = []
    if "last_error" not in st.session_state:
        st.session_state.last_error = ""


def _run_backend() -> None:
    try:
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
        st.session_state.news_data = jokes
        st.session_state.tragedy_news = tragedy_news
        st.session_state.fetch_stats = {
            "total": len(news),
            "safe": len(safe_news),
            "tragedy": len(tragedy_news),
        }
        st.session_state.fetch_errors = fetch_errors
        st.session_state.selected_ids = set()
        st.session_state.video_scripts = []
        if fetch_errors:
            st.session_state.last_error = "抓取新闻时出现错误，详情见下方提示。"
        elif not news:
            st.session_state.last_error = "未抓取到任何新闻，请稍后再试。"
        else:
            st.session_state.last_error = ""
    except Exception as exc:
        st.session_state.last_error = str(exc)


def _render_red_alert() -> None:
    tragedy_news = st.session_state.tragedy_news
    if tragedy_news:
        titles = [item.get("title", "") for item in tragedy_news]
        st.error("高风险新闻警报：\n" + "\n".join(titles))
        st.divider()


def _render_selection_grid() -> list[dict]:
    news_data = st.session_state.news_data
    if not news_data:
        st.info("还没有加载新闻。")
        return []

    categories = sorted({item.get("category", "Uncategorized") for item in news_data})
    tab_labels = [CATEGORY_LABELS.get(category, category) for category in categories]
    tabs = st.tabs(tab_labels)
    id_to_item = {}

    for category, tab in zip(categories, tabs):
        with tab:
            for idx, item in enumerate(news_data):
                if item.get("category") != category:
                    continue
                item_id = f"{category}:{item.get('news_title', '')}:{idx}"
                id_to_item[item_id] = item
                st.subheader(item.get("news_title_cn") or item.get("news_title", ""))
                if item.get("link"):
                    st.write(item.get("link"))
                source_mode = item.get("source_mode")
                if source_mode:
                    st.caption(f"来源模式：{source_mode}")
                resolved_url = item.get("resolved_url")
                if resolved_url:
                    st.caption(f"解析后的真实地址：{resolved_url}")
                unlocker_url = item.get("unlocker_resolved_url")
                if unlocker_url:
                    st.caption(f"Unlocker 解析地址：{unlocker_url}")
                unlocker_source = item.get("unlocker_final_url_source")
                if unlocker_source:
                    st.caption(f"Unlocker 地址来源：{unlocker_source}")
                if item.get("unlocker_is_google_news") is True:
                    st.caption("Unlocker 解析地址仍是 Google News 中转链接")
                gne_extracted = item.get("gne_extracted")
                if gne_extracted:
                    st.write(f"GNE 提取正文：{gne_extracted[:500]}" + ("..." if len(gne_extracted) > 500 else ""))
                summary_cn = item.get("news_summary_cn") or item.get("summary")
                if summary_cn:
                    st.caption(summary_cn)
                article_text = item.get("article_text")
                if article_text:
                    st.write(article_text[:500] + ("..." if len(article_text) > 500 else ""))
                st.code(item.get("greentext_joke", ""), language="text")
                checked = st.checkbox(
                    "选择此条",
                    value=item_id in st.session_state.selected_ids,
                    key=f"select_{item_id}",
                )
                if checked:
                    st.session_state.selected_ids.add(item_id)
                else:
                    st.session_state.selected_ids.discard(item_id)
                st.divider()

    selected_items = [
        id_to_item[item_id]
        for item_id in st.session_state.selected_ids
        if item_id in id_to_item
    ]
    st.write(f"已选择：{len(selected_items)} / 10")
    return selected_items


def _render_video_section(news_data: list[dict]) -> None:
    st.header("视频脚本生成")
    use_custom = st.checkbox("使用自定义新闻", value=False)
    custom_title = st.text_input(
        "自定义标题",
        value="",
        disabled=not use_custom,
        placeholder="输入新闻标题",
    )
    custom_body = st.text_area(
        "自定义正文",
        value="",
        disabled=not use_custom,
        height=160,
        placeholder="输入新闻正文或摘要",
    )
    custom_item = None
    if use_custom and (custom_title.strip() or custom_body.strip()):
        custom_item = {
            "news_title_cn": custom_title.strip(),
            "news_summary_cn": custom_body.strip(),
            "title": custom_title.strip(),
            "summary": custom_body.strip(),
        }

    if not news_data and not use_custom:
        st.info("请先抓取新闻，或使用自定义新闻。")
        return

    def _default_index() -> int:
        if not news_data:
            return 0
        lengths = [
            len(item.get("summary", "")) or len(item.get("news_title", ""))
            for item in news_data
        ]
        return lengths.index(max(lengths))

    selected_item = None
    if not use_custom:
        options = [
            item.get("news_title_cn") or item.get("news_title", "") for item in news_data
        ]
        if options:
            selected_title = st.selectbox(
                "选择视频主题",
                options=options,
                index=_default_index(),
            )
            selected_item = next(
                (
                    item
                    for item in news_data
                    if (item.get("news_title_cn") or item.get("news_title"))
                    == selected_title
                ),
                news_data[0],
            )
    else:
        selected_item = custom_item

    if st.button("生成脚本"):
        try:
            if not selected_item:
                st.session_state.last_error = "自定义新闻为空，请填写标题或正文。"
                st.session_state.video_scripts = []
            else:
                st.session_state.video_scripts = generate_video_scripts(selected_item)
                st.session_state.last_error = ""
        except Exception as exc:
            st.session_state.last_error = str(exc)
            st.session_state.video_scripts = []

    if st.session_state.video_scripts:
        columns = st.columns(3)
        for col, variant in zip(columns, st.session_state.video_scripts):
            with col:
                st.subheader(variant.get("perspective", ""))
                for line in variant.get("script_lines", []):
                    st.write(f"画面：{line.get('visual_prompt', '')}")
                    st.write(f"台词：{line.get('audio_line', '')}")
                    st.write("---")


def _render_export(selected_items: list[dict]) -> None:
    st.header("HTML 导出")
    if not selected_items:
        st.info("请选择要导出的条目。")
        return
    html = render_wechat_html(selected_items)
    st.code(html, language="html")


def _render_script_export() -> None:
    st.header("剧本 JSON 导出")
    scripts = st.session_state.video_scripts
    if not scripts:
        st.info("请先生成视频脚本。")
        return
    script_json = scripts[0].get("script_json", "")
    if not script_json:
        script_lines = scripts[0].get("script_lines") or []
        reconstructed = []
        for idx, line in enumerate(script_lines, start=1):
            visual = line.get("visual_prompt", "")
            angle = ""
            emotion = ""
            if "|" in visual:
                parts = [p.strip() for p in visual.split("|", 1)]
                angle = parts[0] if parts else ""
                emotion = parts[1] if len(parts) > 1 else ""
            reconstructed.append(
                {
                    "id": idx,
                    "angle": angle or "中景",
                    "emotion": emotion or "平静",
                    "text": line.get("audio_line", ""),
                }
            )
        if reconstructed:
            script_json = json.dumps(reconstructed, ensure_ascii=False, indent=2)
    if not script_json:
        st.info("暂无可导出的 JSON。")
        return
    st.code(script_json, language="json")


def main() -> None:
    st.set_page_config(layout="wide", page_title="全球 SNL 情报站")
    _init_state()

    st.title("全球 SNL 情报站")
    if st.session_state.last_error:
        st.error(f"API 连接失败，请重试：{st.session_state.last_error}")

    if st.sidebar.button("一键抓取并吐槽"):
        with st.spinner("正在抓取新闻并生成吐槽..."):
            _run_backend()

    st.subheader("抓取结果")
    stats = st.session_state.fetch_stats
    st.write(f"总量：{stats['total']}，可用：{stats['safe']}，高风险：{stats['tragedy']}")
    if stats["total"] == 0:
        st.warning("没有抓到新闻，可能是网络或 RSS 源暂时不可用。")
    elif stats["safe"] == 0:
        st.warning("全部新闻被判定为高风险，暂无可用内容。")
    if st.session_state.fetch_errors:
        st.error("抓取错误详情：\n" + "\n".join(st.session_state.fetch_errors))
    if st.session_state.news_data:
        failed = [
            item.get("news_title", "")
            for item in st.session_state.news_data
            if item.get("translation_failed")
        ]
        if failed:
            st.warning(
                "以下条目中文翻译失败（已使用原文标题）：\n" + "\n".join(failed)
            )

    _render_red_alert()
    selected_items = _render_selection_grid()
    _render_video_section(st.session_state.news_data)
    _render_script_export()
    _render_export(selected_items)


if __name__ == "__main__":
    main()
