"""Robot Vantrak : récupère toutes les sources gratuites et écrit les fichiers du site.

Lancement : python -m pipeline.main
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import os
import pathlib
import time

import yaml

from . import articles, f1, ics, nascar, outlap, wikipedia
from .common import FR_ZONE, event_id, log

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = SITE / "data"
CACHE_FILE = ROOT / "config" / "cache.json"
SITE_URL = os.environ.get("SITE_URL", "https://nawetiti.github.io/Vantrak/")


def load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def seed_events(registry: list[dict]) -> dict[str, list[dict]]:
    by_name = {s["name"]: s["id"] for s in registry}
    out: dict[str, list[dict]] = {}
    path = ROOT / "config" / "seed" / "courses_2027.csv"
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            sid = by_name.get(r["serie"])
            if not sid:
                continue
            out.setdefault(sid, []).append({
                "name": r["evenement"], "circuit": r["circuit"], "location": "", "country": r["pays"],
                "zone": r["zone"] or FR_ZONE.get(r["pays"], ""), "start": r["debut"], "end": r["fin"],
                "status": "" if r["statut"] == "Confirmé" else r["statut"], "note": r["note"],
                "sessions": [], "source": "Calendrier officiel (saisi à la main)",
            })
    return out


def wiki_seasons(s: dict, years: list[int]) -> list[tuple[int, dict]]:
    seen, out = set(), []
    for y in years:
        for title in wikipedia.season_titles(s["wiki"], y):
            if title in seen:
                continue
            seen.add(title)
            season = wikipedia.load_season(title, y)
            if season:
                out.append((y, season))
    return out


def finalize(s: dict, raw: dict) -> dict:
    # sans nom d'épreuve, le circuit seul, sans la ville et la région qui suivent la virgule
    title = raw.get("name") or re.split(r"\s*[(,]", raw.get("circuit") or "")[0] or s["name"]
    ev = {
        "id": event_id(s["id"], raw["start"], title),
        "series": s["id"], "series_name": s["name"], "title": title,
        "circuit": raw.get("circuit", ""), "location": raw.get("location", ""),
        "country": raw.get("country", ""), "zone": raw.get("zone", "") or s.get("zone", ""),
        "start": raw["start"], "end": raw.get("end") or raw["start"],
        "status": raw.get("status", ""), "note": raw.get("note", ""), "round": raw.get("round"),
        "sessions": raw.get("sessions", []), "winners": raw.get("winners", []),
        "source": raw.get("source", ""), "exhibition": raw.get("exhibition", False),
    }
    return ev


def build_series(s: dict, years: list[int], seeds: dict, cache: dict, now: str, today: str, plans: dict):
    events: list[dict] = []
    standings: list[dict] = []
    covered_years: set[int] = set()

    if s.get("source") == "f1":
        for y in years:
            evs = f1.load(y, cache, now)
            if evs:
                covered_years.add(y)
                events += evs
        standings = f1.standings()
    elif s.get("source") == "nascar":
        for y in years:
            evs = nascar.load(y, s["nascar_series"], cache, now)
            if evs:
                covered_years.add(y)
                events += evs

    seasons = wiki_seasons(s, [y for y in years if y not in covered_years]) if s.get("wiki") else []
    for y, season in seasons:
        winners = season["winners"]
        for raw in season["calendar"]:
            raw = {**raw, "source": "Wikipédia", "winners": winners.get(str(raw.get("round")), []) if raw.get("round") else []}
            events.append(raw)
    if not standings:
        for y, season in sorted(seasons, key=lambda t: t[0], reverse=True):
            if season["standings"]:
                standings = season["standings"]
                break
        if not standings and s.get("source") == "nascar":
            for y in sorted(years, reverse=True):
                for title in wikipedia.season_titles(s["wiki"], y):
                    season = wikipedia.load_season(title, y)
                    if season and season["standings"]:
                        standings = season["standings"]
                        break
                if standings:
                    break

    # données saisies à la main pour une saison que les sources ne couvrent pas encore
    have_upcoming = any((e.get("end") or e["start"]) >= today for e in events)
    if not have_upcoming:
        events += seeds.get(s["id"], [])

    # dédoublonnage (même départ, même circuit)
    uniq, seen = [], set()
    for raw in sorted(events, key=lambda e: e["start"]):
        key = (raw["start"], (raw.get("circuit") or raw.get("name") or "")[:20].lower())
        if key in seen:
            continue
        seen.add(key)
        uniq.append(finalize(s, raw))
    # horaires des séances publiés par les championnats
    uniq, extra = outlap.attach(uniq, plans.get(s["id"], []), today)
    uniq = sorted(uniq + [finalize(s, e) for e in extra], key=lambda e: e["start"])
    return uniq, standings


def lite(e: dict) -> dict:
    timed = [x for x in e["sessions"] if x.get("start", "")[:4].isdigit()]
    race = next((x["start"] for x in reversed(timed) if x["kind"] in ("race", "sprint")), "")
    return {"id": e["id"], "s": e["series"], "t": e["title"], "c": e["circuit"], "co": e["country"],
            "z": e["zone"], "a": e["start"], "b": e["end"], "st": e["status"], "n": len(timed),
            "f": timed[0]["start"] if timed else "", "r": race, "ex": e["exhibition"],
            "w": e["winners"][0]["value"][:80] if e["winners"] else ""}


def next_items(events: list[dict], series: dict, now: str, limit=400, days=21) -> list[dict]:
    """Ce qui arrive, pour le widget : les séances à venir (ou les épreuves sans horaire)."""
    items = []
    horizon = (dt.datetime.fromisoformat(now) + dt.timedelta(days=days)).isoformat()
    for e in events:
        if e["end"] < now[:10]:
            continue
        s = series[e["series"]]
        timed = [x for x in e["sessions"] if x.get("start", "")[:4].isdigit() and not x.get("cancelled")]
        base = {"series": s["name"], "short": s.get("short") or s["name"], "sid": s["id"], "color": s["color"], "title": e["title"],
                "url": f"{SITE_URL}#/course/{e['id']}", "country": e["country"], "zone": e["zone"]}
        if timed:
            for x in timed:
                end = x.get("end") or (dt.datetime.fromisoformat(x["start"].rstrip("Z")) + dt.timedelta(hours=1)).isoformat()[:19] + "Z"
                if end[:19] >= now[:19] and x["start"][:19] <= horizon:
                    items.append({**base, "session": x["name"], "kind": x["kind"], "start": x["start"], "end": end})
        elif e["start"] <= horizon[:10]:
            items.append({**base, "session": "", "kind": "event", "start": e["start"] + "T00:00:00Z",
                          "end": e["end"] + "T23:59:59Z", "allDay": True})
    items.sort(key=lambda i: i["start"])
    return items[:limit]


def for_widget(items: list[dict], limit=80) -> list[dict]:
    """Version courte : les qualifications par catégorie d'une même épreuve tiennent en une ligne."""
    keep = ("series", "short", "sid", "color", "title", "session", "kind", "start", "end", "allDay", "url", "zone")
    out: list[dict] = []
    for it in items:
        it = {k: v for k, v in it.items() if k in keep}
        it["session"] = re.sub(r"\s*\(.*?\)", "", it["session"])
        base = re.sub(r"\s*\d+$", "", it["session"]) if it["kind"] == "qualifying" else it["session"]
        same = next((o for o in out if it["kind"] == "qualifying" and o["kind"] == "qualifying" and o["url"] == it["url"]
                     and o["start"][:10] == it["start"][:10]), None)
        if same:
            same["end"], same["session"] = max(same["end"], it["end"]), base
            continue
        out.append(it)
    return out[:limit]


def write_json(path: pathlib.Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    t0 = time.time()
    cfg = yaml.safe_load((ROOT / "config" / "series.yml").read_text(encoding="utf-8"))
    registry = cfg["series"]
    only = os.environ.get("ONLY")  # pour tester une série : ONLY=wec,f1
    if only:
        registry = [s for s in registry if s["id"] in only.split(",")]
    now_dt = dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)
    now, today = now_dt.isoformat(), now_dt.date().isoformat()
    years = [now_dt.year, now_dt.year + 1]
    cache = load_cache()
    seeds = seed_events(cfg["series"])

    plans = outlap.load(cache)
    all_events, series_out, details = [], [], {}
    for s in registry:
        log(f"• {s['name']}")
        try:
            events, standings = build_series(s, years, seeds, cache, now, today, plans)
        except Exception as exc:  # noqa: BLE001 - une série en panne n'arrête pas les autres
            log(f"  ! {s['id']} : {exc}")
            events, standings = [finalize(s, r) for r in seeds.get(s["id"], [])], []
        all_events += events
        details[s["id"]] = {"events": events, "standings": standings}

    arts = articles.collect(registry, cfg.get("general_feeds", []))
    by_id = {s["id"]: s for s in registry}
    all_events.sort(key=lambda e: (e["start"], e["series"]))
    for s in registry:
        evs = details[s["id"]]["events"]
        upcoming = [e for e in evs if e["end"] >= today]
        series_out.append({
            "id": s["id"], "name": s["name"], "category": s["category"], "zone": s["zone"], "color": s["color"],
            "count": len(evs), "upcoming": len(upcoming), "next": upcoming[0]["id"] if upcoming else None,
            "sessions": any(e["sessions"] for e in evs), "standings": bool(details[s["id"]]["standings"]),
        })
        write_json(DATA / "series" / f"{s['id']}.json", {
            "series": series_out[-1], "events": evs, "standings": details[s["id"]]["standings"],
            "articles": arts.get(s["id"], []),
        })
        (SITE / "ics").mkdir(parents=True, exist_ok=True)
        (SITE / "ics" / f"{s['id']}.ics").write_text(ics.build(f"Vantrak · {s['name']}", evs, SITE_URL), encoding="utf-8")

    window = [e for e in all_events if e["end"] >= (now_dt.date() - dt.timedelta(days=60)).isoformat()]
    (SITE / "ics" / "tout.ics").write_text(ics.build("Vantrak · Toutes les courses", window, SITE_URL), encoding="utf-8")
    write_json(DATA / "events.json", [lite(e) for e in all_events])
    write_json(DATA / "series.json", series_out)
    upcoming_items = next_items(all_events, by_id, now)
    write_json(DATA / "next.json", {"generated": now + "Z", "site": SITE_URL, "items": upcoming_items})
    # version courte pour le widget iPhone : les 30 prochains rendez-vous
    write_json(DATA / "widget.json", {"generated": now + "Z", "site": SITE_URL, "items":
        for_widget(next_items(all_events, by_id, now, limit=300, days=150))})  # même en trêve, il y a toujours un prochain rendez-vous
    latest = sorted((a for lst in arts.values() for a in lst), key=lambda a: -a["ts"])
    seen, top = set(), []
    for a in latest:
        if a["link"] not in seen:
            seen.add(a["link"])
            top.append(a)
    write_json(DATA / "articles.json", top[:60])
    write_json(DATA / "meta.json", {"generated": now + "Z", "events": len(all_events), "series": len(series_out),
                                    "seconds": round(time.time() - t0)})
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"Terminé : {len(all_events)} épreuves, {len(series_out)} séries, {round(time.time() - t0)} s")


if __name__ == "__main__":
    main()
