"""Open / play a YouTube video for a search query in the default browser.

No API key needed: we fetch the search results page, grab the first video id,
and open the watch URL so a video actually starts playing. Falls back to the
results page if scraping fails.
"""
import re
import urllib.parse
import webbrowser

import requests

from core.tool import tool

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def _first_video(query: str) -> "tuple[str | None, str | None]":
    """Return (video_id, title) for the top YouTube result, best-effort."""
    url = "https://www.youtube.com/results?" + urllib.parse.urlencode(
        {"search_query": query, "hl": "en"}
    )
    try:
        html = requests.get(url, headers=_HEADERS, timeout=12).text
    except requests.RequestException:
        return None, None

    vid = re.search(r'"videoId":"([\w-]{11})"', html)
    if not vid:
        return None, None
    video_id = vid.group(1)

    title = None
    tmatch = re.search(
        r'"videoId":"' + re.escape(video_id) + r'".*?"title":\{"runs":\[\{"text":"(.*?)"',
        html, flags=re.DOTALL,
    )
    if tmatch:
        title = tmatch.group(1).encode().decode("unicode_escape", errors="ignore")
    return video_id, title


@tool(
    name="open_youtube",
    description="Open and play a video on YouTube (online) for a topic, song, or title. "
                "Use when the user wants to watch something on YouTube or online — NOT a "
                "file saved on their own computer (use play_video for local files).",
    parameters={"query": "What to search for on YouTube (song, topic, or video title)"},
    examples=[
        "play lofi hip hop on youtube",
        "open a video about black holes",
        "watch the latest spacex launch",
    ],
)
def open_youtube(query: str = "") -> str:
    query = (query or "").strip()
    if not query:
        return "I need to know what you'd like to watch on YouTube."

    video_id, title = _first_video(query)
    if video_id:
        webbrowser.open(f"https://www.youtube.com/watch?v={video_id}")
        if title:
            return f"Playing {title} on YouTube."
        return f"Playing the top result for {query} on YouTube."

    # Fallback: open the search results page.
    results = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query})
    webbrowser.open(results)
    return f"Opening YouTube search results for {query}."
