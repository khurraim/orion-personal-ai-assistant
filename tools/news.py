"""Fetch recent news headlines for a topic via Google News RSS (no API key)."""
import urllib.parse

import feedparser

from core.bus import bus
from core.tool import tool

_MAX_HEADLINES = 5


@tool(
    name="news",
    description="Get the latest news headlines about a topic, person, place, or "
                "company. Use for any request about news, headlines, or current events.",
    parameters={"topic": "The subject to fetch news about (e.g. 'AI', 'Tesla', 'Pakistan')"},
    examples=[
        "tell me the news about artificial intelligence",
        "what's happening with the stock market",
        "latest headlines on climate change",
    ],
)
def news(topic: str = "") -> str:
    topic = (topic or "").strip() or "world"
    feed_url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": topic, "hl": "en-US", "gl": "US", "ceid": "US:en"}
    )

    parsed = feedparser.parse(feed_url)
    entries = parsed.entries[:_MAX_HEADLINES]
    if not entries:
        return f"I couldn't find any recent news about {topic}."

    # Rich payload for the HUD (clickable list).
    items = []
    for e in entries:
        title = getattr(e, "title", "")
        # Google News titles look like "Headline - Source"; trim the source tail.
        headline = title.rsplit(" - ", 1)[0] if " - " in title else title
        items.append({
            "title": headline,
            "source": getattr(getattr(e, "source", None), "title", "") or "",
            "link": getattr(e, "link", ""),
        })
    bus.publish("news", {"topic": topic, "items": items})

    spoken = f"Here are the top headlines about {topic}. "
    spoken += " ... ".join(f"{i + 1}. {it['title']}." for i, it in enumerate(items))
    return spoken
