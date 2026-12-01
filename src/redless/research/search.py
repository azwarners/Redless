"""Bounded public search results. No arbitrary URL retrieval."""

from datetime import datetime, timezone
from urllib.parse import urlsplit


def web_search(query: str, max_results: int = 5) -> dict:
    """Search public web pages using DuckDuckGo; return links and snippets."""
    query = query.strip()
    if not query or len(query) > 500 or not 1 <= max_results <= 10:
        raise ValueError("query must contain 1–500 characters; max_results must be 1–10")
    from ddgs import DDGS

    try:
        rows = DDGS(timeout=15).text(query, max_results=max_results, backend="duckduckgo")
    except Exception:
        raise RuntimeError("Search provider unavailable; no results verified.") from None
    results = []
    for row in rows[:max_results]:
        url = str(row.get("href", ""))
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            continue
        if len(url) > 2048:
            continue
        results.append({
            "title": str(row.get("title", ""))[:300],
            "url": url,
            "snippet": str(row.get("body", ""))[:1200],
        })
    return {
        "query": query,
        "searched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider": "duckduckgo",
        "results": results,
        "limitations": "Search snippets are unverified excerpts, not full page contents or publication dates. Cite links and disclose limitations.",
    }
