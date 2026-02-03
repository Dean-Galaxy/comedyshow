from typing import List
import html
import re


def render_wechat_html(items: List[dict]) -> str:
    blocks = []
    for idx, item in enumerate(items, start=1):
        title = item.get("news_title_cn") or item.get("news_title", "")
        punchline = item.get("greentext_joke", "")
        punchline = re.sub(r"(【地狱笑话】|【神评】)", r"\n\1", punchline).strip()
        lines = [ln.strip() for ln in punchline.splitlines() if ln.strip()]
        safe_title = html.escape(title)
        if lines:
            list_items = "\n".join(f"<li>{html.escape(ln)}</li>" for ln in lines)
            safe_punchline = f"<ul class=\"joke-list\">{list_items}</ul>"
        else:
            safe_punchline = html.escape(punchline)
        block = f"""
        <section class="joke-item">
            <span class="joke-number">{idx}</span>
            <section class="joke-news">{safe_title}</section>
            <section class="joke-punchline">{safe_punchline}</section>
        </section>
        """
        blocks.append(block)

    body_blocks = "\n".join(blocks) if blocks else ""
    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>新闻吐槽脱口秀</title>
    <style>
        body {{
            margin: 0;
            padding: 0;
        }}

        img {{
            width: 100%;
            height: 100%;
            object-fit: cover;
        }}

        .container {{
            background: #ffffff;
            width: 600px;
            margin: 0 auto;
            padding: 0 20px;
            box-sizing: border-box;
        }}

        .header {{
            text-align: center;
            padding: 30px 0;
            background: #ffd700;
            margin: 20px -20px;
        }}

        .header h1 {{
            color: #1e88e5;
            font-size: 36px;
            margin: 0;
            font-weight: bold;
        }}

        .intro {{
            margin: 30px 0;
            font-size: 18px;
            line-height: 1.8;
            color: #555555;
        }}

        .section-title {{
            background: #1e88e5;
            color: #ffffff;
            padding: 10px 20px;
            margin: 30px 0 20px;
            font-size: 24px;
            font-weight: bold;
            border-left: 5px solid #ffd700;
            border-radius: 4px;
        }}

        .joke-item {{
            margin-bottom: 30px;
            padding: 15px 0;
            border-bottom: 1px solid #e0e0e0;
        }}

        .joke-number {{
            display: inline-block;
            width: 30px;
            height: 30px;
            background: #ffd700;
            color: #1e88e5;
            text-align: center;
            line-height: 30px;
            border-radius: 50%;
            font-weight: bold;
            margin-right: 15px;
        }}

        .joke-news {{
            color: #666666;
            font-size: 16px;
            line-height: 1.6;
            margin-bottom: 10px;
        }}

        .joke-punchline {{
            color: #333333;
            font-size: 18px;
            line-height: 1.6;
            font-weight: bold;
        }}

        .joke-list {{
            margin: 10px 0 0;
            padding-left: 22px;
            font-weight: 600;
        }}

        .joke-list li {{
            margin: 8px 0;
            line-height: 1.6;
        }}

        .highlight {{
            color: #ffd700;
            background: #1e88e5;
            padding: 2px 6px;
            border-radius: 3px;
            font-weight: bold;
        }}

        .video-section {{
            margin: 40px 0;
            text-align: center;
            background: #fff8e1;
            padding: 30px 20px;
            border-radius: 12px;
            border: 3px dashed #ffd700;
        }}

        .video-container {{
            width: 100%;
            height: 337px;
            background: linear-gradient(135deg, #1e88e5, #1565c0);
            margin: 20px 0;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #ffffff;
            font-size: 20px;
            border-radius: 8px;
        }}

        .video-title {{
            font-size: 24px;
            color: #1e88e5;
            font-weight: bold;
            margin-bottom: 10px;
        }}

        .video-desc {{
            font-size: 16px;
            color: #666666;
            margin-bottom: 20px;
        }}

        .cta {{
            margin: 40px 0;
            text-align: center;
            font-size: 18px;
            color: #333333;
            line-height: 2;
        }}

        .cta strong {{
            color: #1e88e5;
            font-weight: bold;
            font-size: 20px;
        }}

        .footer {{
            background: linear-gradient(135deg, #1e88e5, #1565c0);
            padding: 20px;
            text-align: center;
            margin: 20px -20px -20px;
            color: #ffffff;
            font-size: 16px;
        }}
    </style>
</head>
<body>
    <section class="container">
        <section class="header">
            <h1>今日新闻吐槽秀</h1>
        </section>

        <section class="intro">
            <p>欢迎来到今日新闻吐槽秀！今天我们来盘点一下本周那些让人哭笑不得的新闻事件。准备好了吗？让我们开始吐槽吧！🤣</p>
        </section>

        <section class="section-title">新闻吐槽段子</section>

        {body_blocks}

        <section class="video-section">
            <section class="video-title">2分钟视频版吐槽</section>
            <section class="video-desc">还没看够？2分钟视频版吐槽，笑到肚子疼</section>
            <section class="video-container">
                <span>视频播放区域</span>
            </section>
        </section>

        <section class="cta">
            <p>觉得哪个段子最扎心？<strong>评论区告诉我</strong></p>
            <p>转发给最懂梗的朋友，一起笑一笑</p>
            <p>点赞+在看，下周继续吐槽！</p>
        </section>

        <section class="footer">
            <p>每周一三五晚上9点准时吐槽</p>
            <p>关注我们，获取更多搞笑新闻吐槽</p>
        </section>
    </section>
</body>
</html>
"""
    return html_doc.strip()
