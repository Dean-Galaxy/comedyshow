from typing import List


def render_wechat_html(items: List[dict]) -> str:
    blocks = []
    for item in items:
        title = item.get("news_title_cn") or item.get("news_title", "")
        greentext = item.get("greentext_joke", "")
        god_reply = item.get("god_reply", "")
        block = f"""
        <div style="margin: 24px auto; max-width: 720px; font-family: Arial, sans-serif;">
          <h2 style="text-align: center; color: #111;">{title}</h2>
          <pre style="background:#111;color:#fff;padding:16px;border-radius:6px;white-space:pre-wrap;">
{greentext}
          </pre>
          <p style="text-align:center;color:#111;font-weight:bold;">
            {god_reply}
          </p>
        </div>
        """
        blocks.append(block)

    html = """
    <div style="background:#fff;color:#111;padding:24px;">
    """
    html += "\n".join(blocks)
    html += "\n</div>"
    return html.strip()
