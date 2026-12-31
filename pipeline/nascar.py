"""NASCAR : flux public cf.nascar.com (séances, horaires et résultats de chaque séance)."""
from __future__ import annotations

import re

from .common import COUNTRIES, http_get, log

BASE = "https://cf.nascar.com/cacher"
RUN_KIND = {1: "practice", 2: "qualifying", 3: "race"}
PREFIX = {1: "NCS ", 2: "NOAPS ", 3: "NCTS "}

_lists: dict[int, dict] = {}


def _race_list(year: int) -> dict:
    if year not in _lists:
        _lists[year] = http_get(f"{BASE}/{year}/race_list_basic.json", as_json=True) or {}
    return _lists[year]


def _fr(name: str) -> str:
    n = name.strip()
    for a, b in (("Practice", "Essais"), ("Qualifying", "Qualifications"), ("Race", "Course")):
        n = n.replace(a, b)
    return n


def _results(rows, key_name, top=10):
    out = []
    for r in sorted((r for r in rows if r.get("finishing_position")), key=lambda r: r["finishing_position"])[:top]:
        out.append({"pos": r["finishing_position"], "name": r.get(key_name, ""),
                    "team": r.get("team_name") or r.get("manufacturer", ""),
                    "info": f"#{r['car_number']}" if r.get("car_number") else ""})
    return out


def load(year: int, series_num: int, cache: dict, now: str) -> list[dict]:
    races = _race_list(year).get(f"series_{series_num}", [])
    us = COUNTRIES["United States"]
    events = []
    for r in races:
        start = (r.get("race_date") or r.get("date_scheduled") or "")[:10]
        if not start or start.startswith("1900"):
            continue
        sched = [s for s in r.get("schedule", []) if s.get("run_type") in RUN_KIND]
        sessions = [{"name": _fr(s["event_name"]), "kind": RUN_KIND[s["run_type"]],
                     "start": s["start_time_utc"][:19] + "Z", "end": "", "cancelled": False, "results": []}
                    for s in sched]
        race_start = next((x["start"] for x in sessions if x["kind"] == "race"),
                          (r.get("race_date") or start)[:19] + "Z")
        race_done = start < now[:10]
        if race_done:
            key = f"nascar:{r['race_id']}"
            feed = cache.get(key)
            if feed is None:
                wf = http_get(f"{BASE}/{year}/{series_num}/{r['race_id']}/weekend-feed.json", as_json=True)
                feed = {"runs": [], "race": []}
                if wf:
                    for run in wf.get("weekend_runs", []):
                        feed["runs"].append({"name": _fr(run.get("run_name", "").replace(PREFIX.get(series_num, ""), "")),
                                             "kind": RUN_KIND.get(run.get("run_type"), "other"),
                                             "start": (run.get("run_date_utc") or "")[:19] + "Z",
                                             "results": _results(run.get("results", []), "driver_name")})
                    for wr in wf.get("weekend_race", [])[:1]:
                        feed["race"] = _results(wr.get("results", []), "driver_fullname")
                    cache[key] = feed
            # on remplace l'horaire par les séances réellement disputées, avec leurs résultats
            if feed.get("runs") or feed.get("race"):
                sessions = [{**run, "end": "", "cancelled": False} for run in feed["runs"]]
                sessions = [x for x in sessions if x["kind"] != "race" or x["results"]]
                sessions.append({"name": "Course", "kind": "race", "start": race_start,
                                 "end": "", "cancelled": False, "results": feed.get("race", [])})
        sessions.sort(key=lambda s: s["start"])
        first = min([x["start"][:10] for x in sessions if x["start"][:4].isdigit()] + [start])
        events.append({
            "name": re.sub(r"^NASCAR .*?Series Race at\s+", "", r.get("race_name", "").strip()), "circuit": r.get("track_name", ""), "location": "",
            "country": us[0], "zone": us[1], "start": first, "end": start,
            "sessions": sessions, "source": "NASCAR",
            "exhibition": r.get("race_type_id") != 1,
        })
    log(f"  NASCAR {year} série {series_num} : {len(events)} courses")
    return events
