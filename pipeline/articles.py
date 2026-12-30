"""Articles : flux RSS dédiés à chaque série + flux généralistes rattachés par mots-clés."""
from __future__ import annotations

import calendar
import re

import feedparser

from .common import http_get, log


def _entries(url: str, source: str, lang: str) -> list[dict]:
    text = http_get(url, timeout=20, retries=1)
    if not text:
        return []
    feed = feedparser.parse(text)
    out = []
    for e in feed.entries[:40]:
        link = e.get("link", "")
        if not link.startswith(("https://", "http://")):
            continue
        t = e.get("published_parsed") or e.get("updated_parsed")
        when = calendar.timegm(t) if t else 0
        img = ""
        for m in (e.get("media_content") or []) + (e.get("media_thumbnail") or []):
            if m.get("url", "").startswith("https://"):
                img = m["url"]
                break
        if not img:
            for enc in e.get("enclosures", []):
                if enc.get("type", "").startswith("image") and enc.get("href", "").startswith("https://"):
                    img = enc["href"]
                    break
        out.append({"title": re.sub(r"\s+", " ", e.get("title", "")).strip(), "link": link, "ts": when,
                    "source": source, "lang": lang, "image": img})
    return out


def _source_name(url: str) -> tuple[str, str]:
    host = url.split("/")[2]
    lang = "fr" if host.startswith("fr.") or host.endswith(".fr") else "en"
    name = "Motorsport.com" if "motorsport.com" in host else host.replace("www.", "")
    return name, lang


def collect(series: list[dict], general: list[dict], per_series=15) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {s["id"]: [] for s in series}
    for s in series:
        for url in s.get("rss", []) or []:
            name, lang = _source_name(url)
            result[s["id"]] += _entries(url, name, lang)
    pool = []
    for g in general:
        pool += _entries(g["url"], g["source"], g.get("lang", "en"))
    for art in pool:
        for s in series:
            for kw in s.get("keywords", []):
                if re.search(rf"(?<![\w-]){re.escape(kw)}(?![\w-])", art["title"]):
                    result[s["id"]].append(art)
                    break
    for sid, lst in result.items():
        seen, uniq = set(), []
        for a in sorted(lst, key=lambda a: -a["ts"]):
            if a["link"] in seen or not a["title"]:
                continue
            seen.add(a["link"])
            uniq.append(a)
        result[sid] = uniq[:per_series]
    log(f"  articles : {sum(len(v) for v in result.values())} rattachés")
    return result
