"""Pakistan Stock Exchange (PSX) — live market data via web scraping.

Scrapes the official PSX Data Portal (dps.psx.com.pk):
  * market-watch  -> every listed symbol (price, change, %, volume)
  * indices       -> KSE-100 and other index levels

Registers four read-only tools:
  * market_summary -> overall market condition (KSE-100 + advancers/decliners)
  * top_gainers    -> stocks that are up the most
  * top_losers     -> stocks that are down the most
  * stock_quote    -> price/change for one symbol

Data is cached briefly so several questions in a row don't re-download the
whole table.
"""
import time

import requests
from bs4 import BeautifulSoup

from core.bus import bus
from core.tool import tool

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
}
_MARKET_URL = "https://dps.psx.com.pk/market-watch"
_INDICES_URL = "https://dps.psx.com.pk/indices"
_CACHE_TTL = 60.0  # seconds

_cache: dict = {"market": (0.0, None), "indices": (0.0, None)}


def _num(text: str) -> float:
    try:
        return float(text.replace(",", "").replace("%", "").strip())
    except (ValueError, AttributeError):
        return 0.0


def _fetch_market() -> "list[dict]":
    ts, data = _cache["market"]
    if data is not None and time.time() - ts < _CACHE_TTL:
        return data

    resp = requests.get(_MARKET_URL, headers=_HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    table = soup.find("table")
    rows = []
    body = table.find("tbody") if table else None
    for tr in (body.find_all("tr") if body else []):
        td = tr.find_all("td")
        if len(td) < 11:
            continue
        # cols: symbol, sector, listed, ldcp, open, high, low, close, change, %chg, volume
        rows.append({
            "symbol": td[0].get_text(strip=True),
            "price": _num(td[7].get_text()),
            "change": _num(td[8].get_text()),
            "pct": _num(td[9].get_text()),
            "volume": _num(td[10].get_text()),
        })
    _cache["market"] = (time.time(), rows)
    return rows


def _fetch_index(name: str = "KSE100") -> "dict | None":
    ts, data = _cache["indices"]
    if data is None or time.time() - ts >= _CACHE_TTL:
        resp = requests.get(_INDICES_URL, headers=_HEADERS, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        table = soup.find("table")
        data = {}
        body = table.find("tbody") if table else None
        for tr in (body.find_all("tr") if body else []):
            td = tr.find_all("td")
            if len(td) < 6:
                continue
            # cols: index, high, low, current, change, %change
            data[td[0].get_text(strip=True).upper()] = {
                "current": _num(td[3].get_text()),
                "change": _num(td[4].get_text()),
                "pct": _num(td[5].get_text()),
            }
        _cache["indices"] = (time.time(), data)
    return data.get(name.upper())


def _publish(title: str, rows: "list[dict]") -> None:
    """Show a snapshot in the HUD FILE SYSTEM panel (reused as a generic list)."""
    items = [{
        "name": f"{r['symbol']}  {r['price']:.2f}",
        "type": "file",
        "size": f"{r['pct']:+.2f}%",
        "path": f"chg {r['change']:+.2f}   vol {int(r['volume']):,}",
    } for r in rows]
    bus.publish("files", {"mode": "find", "title": title, "count": len(items), "items": items})


# --------------------------------------------------------------------------
@tool(
    name="market_summary",
    description="Overall condition of the Pakistan Stock Exchange (PSX): the KSE-100 "
                "index level and change, and how many stocks are up vs down. Use for "
                "'how is the market', 'condition of the market', 'is the market up or down'.",
    parameters={},
    examples=["how is the stock market today", "what's the condition of the market",
              "is the PSX up or down"],
)
def market_summary() -> str:
    try:
        rows = _fetch_market()
        kse = _fetch_index("KSE100")
    except Exception as exc:  # noqa: BLE001
        return f"I couldn't reach the Pakistan Stock Exchange right now ({exc})."

    up = sum(1 for r in rows if r["pct"] > 0)
    down = sum(1 for r in rows if r["pct"] < 0)
    flat = sum(1 for r in rows if r["pct"] == 0)
    traded = [r for r in rows if r["volume"] > 0]
    gainer = max(traded, key=lambda r: r["pct"], default=None)
    loser = min(traded, key=lambda r: r["pct"], default=None)

    parts = []
    if kse:
        direction = "up" if kse["change"] >= 0 else "down"
        parts.append(
            f"The KSE 100 index is at {kse['current']:,.0f}, {direction} "
            f"{abs(kse['change']):,.0f} points or {abs(kse['pct']):.2f} percent."
        )
    parts.append(f"{up} stocks are up, {down} are down, and {flat} are unchanged.")
    if gainer:
        parts.append(f"Top gainer is {gainer['symbol']} at plus {gainer['pct']:.1f} percent.")
    if loser:
        parts.append(f"Top loser is {loser['symbol']} at {loser['pct']:.1f} percent.")

    if kse:
        _publish("PSX — KSE100", [{"symbol": "KSE100", "price": kse["current"],
                                   "change": kse["change"], "pct": kse["pct"], "volume": 0}])
    return " ".join(parts)


@tool(
    name="top_gainers",
    description="The PSX stocks that are UP the most today (top gainers / biggest "
                "risers). Use for 'which stocks are up', 'top gainers', 'what's rising'.",
    parameters={"count": "How many stocks to report (default 5)"},
    examples=["which stocks are up", "show me the top gainers", "what's rising on the PSX"],
)
def top_gainers(count: int = 5) -> str:
    try:
        rows = _fetch_market()
    except Exception as exc:  # noqa: BLE001
        return f"I couldn't reach the Pakistan Stock Exchange right now ({exc})."

    try:
        n = max(1, min(int(count), 15))
    except (ValueError, TypeError):
        n = 5
    traded = [r for r in rows if r["volume"] > 0 and r["pct"] > 0]
    top = sorted(traded, key=lambda r: r["pct"], reverse=True)[:n]
    if not top:
        return "No stocks are trading up right now."
    _publish("PSX — Top Gainers", top)
    spoken = ", ".join(f"{r['symbol']} up {r['pct']:.1f} percent at {r['price']:.2f}"
                       for r in top)
    return f"Top gainers on the PSX: {spoken}."


@tool(
    name="top_losers",
    description="The PSX stocks that are DOWN the most today (top losers / biggest "
                "fallers). Use for 'which stocks are down', 'top losers', 'what's falling'.",
    parameters={"count": "How many stocks to report (default 5)"},
    examples=["which stocks are down", "show me the top losers", "what's falling on the PSX"],
)
def top_losers(count: int = 5) -> str:
    try:
        rows = _fetch_market()
    except Exception as exc:  # noqa: BLE001
        return f"I couldn't reach the Pakistan Stock Exchange right now ({exc})."

    try:
        n = max(1, min(int(count), 15))
    except (ValueError, TypeError):
        n = 5
    traded = [r for r in rows if r["volume"] > 0 and r["pct"] < 0]
    bottom = sorted(traded, key=lambda r: r["pct"])[:n]
    if not bottom:
        return "No stocks are trading down right now."
    _publish("PSX — Top Losers", bottom)
    spoken = ", ".join(f"{r['symbol']} down {abs(r['pct']):.1f} percent at {r['price']:.2f}"
                       for r in bottom)
    return f"Top losers on the PSX: {spoken}."


@tool(
    name="stock_quote",
    description="The current price and change for ONE Pakistan Stock Exchange company by "
                "its ticker symbol. Use for 'price of OGDC', 'how is HBL doing', 'what is "
                "ENGRO trading at'.",
    parameters={"symbol": "The PSX ticker symbol, e.g. OGDC, HBL, ENGRO, PSO, LUCK"},
    examples=["what's the price of OGDC", "how is HBL doing", "quote for engro"],
)
def stock_quote(symbol: str = "") -> str:
    symbol = (symbol or "").strip().upper()
    if not symbol:
        return "Tell me the stock symbol, like OGDC or HBL."
    try:
        rows = _fetch_market()
    except Exception as exc:  # noqa: BLE001
        return f"I couldn't reach the Pakistan Stock Exchange right now ({exc})."

    match = next((r for r in rows if r["symbol"] == symbol), None)
    if match is None:
        match = next((r for r in rows if symbol in r["symbol"]), None)
    if match is None:
        return f"I couldn't find a stock called {symbol} on the PSX."

    _publish(f"PSX — {match['symbol']}", [match])
    direction = "up" if match["change"] >= 0 else "down"
    return (f"{match['symbol']} is trading at {match['price']:.2f} rupees, {direction} "
            f"{abs(match['change']):.2f} or {abs(match['pct']):.2f} percent. "
            f"Volume is {int(match['volume']):,}.")
